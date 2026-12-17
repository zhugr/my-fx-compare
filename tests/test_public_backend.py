"""Production contract tests with fake providers and no cloud or provider traffic."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

from httpx import ASGITransport, AsyncClient

from production_backend.app import Connector, Settings, create_app, from_env
from production_backend.models import QuoteRequest, TransferPreview
from production_backend.state import BudgetExceeded, FirestoreState, Grant, next_budget


ORIGIN = 'https://zhugr.github.io'
HEADERS = {'origin': ORIGIN}
NOW = datetime(2026, 12, 17, 1, tzinfo=timezone.utc)
QUERY = dict(provider='wise', product='transfer_preview', source='MYR', target='JPY',
             amount='100', side='send', pay_in='fpx', pay_out='bank_transfer')
SELECTED = QuoteRequest.parse(QUERY)


def access(**updates):
    return dict(environment='production', enabled=True, public_display=True, comparison=True,
                revision='r1', rights_ref='test-only-permission', valid_until=NOW + timedelta(minutes=1),
                scopes=[SELECTED.scope], max_amount='500', per_minute=2, per_day=4,
                max_quote_age=30) | updates


def preview():
    return TransferPreview(SELECTED, 'production', Decimal('40'), Decimal('100'), Decimal('3900'),
                           Decimal('2.50'), 'MYR', NOW, NOW + timedelta(minutes=1))


class PublicBackendTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.grant = Grant.read(access(), SELECTED, NOW)
        self.state = Mock(reserve=Mock(return_value=self.grant), authorized=Mock(return_value=True))
        self.fetch = AsyncMock(return_value=preview())
        self.connector = Connector('production', ('FX_SECRET_WISE_TEST',), self.fetch)
        self.settings = Settings(enabled=True, origins=(ORIGIN,))

    def client(self, settings=None, connector=None, env=None, **extra):
        return self.connect(create_app(
            settings or self.settings, state=self.state,
            connectors={SELECTED.key: connector or self.connector},
            env={'FX_SECRET_WISE_TEST': 'fixture-only'} if env is None else env, wall=lambda: NOW, **extra,
        ))

    def connect(self, app):
        client = AsyncClient(transport=ASGITransport(app=app), base_url='http://testserver')
        self.addAsyncCleanup(client.aclose)
        return client

    async def post(self, client, **extra):
        return await client.post('/v1/quotes', **({'json': QUERY, 'headers': HEADERS} | extra))

    async def test_shipped_entrypoint_has_no_adapter_or_cloud_client_even_with_flag(self):
        with (
            patch.dict('os.environ', {'FX_ENABLE_PRODUCTION':'true', 'FX_ENV':'production',
                       'FX_ALLOWED_ORIGINS':ORIGIN, 'FX_FIRESTORE_PROJECT':'unused'}, clear=True),
            patch.object(FirestoreState, 'connect') as connect,
        ):
            client = self.connect(from_env())
            health = await client.get('/healthz')
            self.assertEqual(health.json(), {'status': 'ok'})
            self.assertEqual(health.headers['cache-control'], 'no-store')
            self.assertEqual((await self.post(client)).status_code, 503)
            self.assertEqual((await client.get('/.env')).status_code, 404)
            connect.assert_not_called()

    async def test_disabled_or_sandbox_connector_cannot_reserve_or_call(self):
        scenarios = (
            self.client(Settings(origins=(ORIGIN,))),
            self.client(Settings(environment='test', origins=(ORIGIN,))),
            self.client(connector=replace(self.connector, environment='sandbox')),
        )
        for client in scenarios:
            self.assertEqual((await self.post(client)).json(), {'status':'unavailable'})
        self.state.reserve.assert_not_called()
        self.fetch.assert_not_awaited()
        with self.assertRaises(ValueError):
            Settings(environment='test', enabled=True)
        with self.assertRaises(ValueError):
            Settings(origins=('*',))

    async def test_cors_and_request_validation_precede_budget_and_provider(self):
        client = self.client()
        offered = {'access-control-request-method':'POST', 'access-control-request-headers':'content-type'}
        accepted = await client.options('/v1/quotes', headers=offered | HEADERS)
        blocked = await client.options('/v1/quotes', headers=offered | {'origin':'https://unapproved.example'})
        self.assertEqual(accepted.headers['access-control-allow-origin'], ORIGIN)
        self.assertNotIn('access-control-allow-origin', blocked.headers)
        for headers in ({}, {'origin':'https://unapproved.example'}, [('origin', ORIGIN), ('origin', ORIGIN)]):
            self.assertEqual((await self.post(client, headers=headers)).status_code, 403)
        for changes in (dict(amount='0'), dict(amount='1e3'), dict(source='USD'), dict(side='receive', amount='100.01'),
                        dict(product='card'), dict(extra='field'), dict(provider=[])):
            self.assertEqual((await self.post(client, json=QUERY | changes)).status_code, 400)
        duplicate = json.dumps(QUERY)[:-1] + ', "amount": "500"}'
        content_headers = HEADERS | {'content-type':'application/json'}
        self.assertEqual((await client.post('/v1/quotes', content=duplicate, headers=content_headers)).status_code, 400)
        self.assertEqual((await client.post('/v1/quotes', content=' ' * 4097, headers=content_headers)).status_code, 413)
        self.state.reserve.assert_not_called()
        self.fetch.assert_not_awaited()

    async def test_mocked_preview_has_correct_provenance_and_bounded_expiry(self):
        self.state.reserve.return_value = replace(self.grant, valid_until=NOW + timedelta(seconds=10))
        result = await self.post(self.client())
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers['cache-control'], 'no-store')
        quote = result.json()['quote']
        self.assertEqual(quote['quote_kind'], 'indicative_transfer_preview')
        self.assertFalse(quote['rankable'])
        self.assertEqual(quote['expires_at'], (NOW + timedelta(seconds=10)).isoformat())
        self.assertNotIn('fixture-only', result.text)
        self.fetch.assert_awaited_once_with(SELECTED, {'FX_SECRET_WISE_TEST':'fixture-only'})

    async def test_missing_grant_missing_credential_and_shared_limit_block_provider(self):
        client = self.client()
        self.state.reserve.return_value = None
        self.assertEqual((await self.post(client)).status_code, 503)
        self.state.reserve.return_value = self.grant
        self.assertEqual((await self.post(self.client(env={}))).status_code, 503)
        self.state.reserve.side_effect = BudgetExceeded(42)
        limited = await self.post(client)
        self.assertEqual((limited.status_code, limited.headers['retry-after']), (429, '42'))
        self.fetch.assert_not_awaited()

    async def test_ingress_limit_is_bounded_and_recovers(self):
        time = [0]
        client = self.client(Settings(enabled=True, origins=(ORIGIN,), public_per_minute=1),
                             clock=lambda: time[0])
        await self.post(client, headers={'origin':'https://unapproved.example'})
        self.assertEqual((await self.post(client)).status_code, 200)
        self.assertEqual((await self.post(client)).status_code, 429)
        time[0] = 60
        self.assertEqual((await self.post(client)).status_code, 200)
        self.assertEqual(self.fetch.await_count, 2)

    async def test_invalid_stale_or_revoked_response_is_never_exposed(self):
        client = self.client()
        for invalid in (replace(preview(), environment='sandbox'), replace(preview(), expires_at=NOW),
                        replace(preview(), fee_currency='USD'), replace(preview(), send=Decimal('500'))):
            with self.subTest(invalid=invalid):
                self.fetch.return_value = invalid
                self.assertEqual((await self.post(client)).json(), {'status':'unavailable'})
        self.fetch.return_value = preview()
        self.state.authorized.return_value = False
        self.assertEqual((await self.post(client)).json(), {'status':'unavailable'})
        self.fetch.side_effect = RuntimeError('fixture-sensitive-data')
        with self.assertLogs('uvicorn.error', level='INFO') as logs:
            result = await self.post(client)
        self.assertNotIn('fixture-sensitive-data', result.text + ''.join(logs.output))


class FirestoreContractTests(unittest.TestCase):
    def test_grant_requires_exact_scope_caps_dates_and_rights(self):
        for changes in (dict(environment='sandbox'), dict(public_display=False), dict(comparison=False),
                        dict(enabled=1), dict(valid_until=NOW), dict(max_amount='99'),
                        dict(scopes=['MYR:USD:send:fpx:bank_transfer']), dict(per_minute=13),
                        dict(rights_ref='')):
            self.assertIsNone(Grant.read(access(**changes), SELECTED, NOW))

    def test_both_budgets_are_reserved_in_one_transaction(self):
        records = {name:Mock() for name in ('grant_wise_transfer_preview', 'budget_global', 'budget_wise')}
        records['grant_wise_transfer_preview'].get.return_value.to_dict.return_value = access()
        records['budget_global'].get.return_value.to_dict.return_value = None
        records['budget_wise'].get.return_value.to_dict.return_value = None
        client = Mock()
        client.collection.return_value.document.side_effect = records.__getitem__
        transaction = client.transaction.return_value
        state = FirestoreState(client, lambda fn: fn)
        self.assertIsNotNone(state.reserve(SELECTED, NOW))
        self.assertEqual([call.args[0] for call in transaction.set.call_args_list],
                         [records['budget_global'], records['budget_wise']])
        transaction.reset_mock()
        seconds = int(NOW.timestamp())
        records['budget_wise'].get.return_value.to_dict.return_value = {
            'minute_window':seconds // 60, 'minute_count':2,
        }
        with self.assertRaises(BudgetExceeded):
            state.reserve(SELECTED, NOW)
        transaction.set.assert_not_called()

    def test_budget_periods_roll_over_without_resetting_daily_tally(self):
        first = next_budget({}, 59, 1, 2)
        with self.assertRaises(BudgetExceeded):
            next_budget(first, 59, 1, 2)
        second = next_budget(first, 60, 1, 2)
        self.assertEqual((second['minute_count'], second['day_count']), (1, 2))
        with self.assertRaises(BudgetExceeded):
            next_budget(second, 120, 1, 2)
        self.assertEqual(next_budget(second, 86400, 1, 2)['day_count'], 1)
