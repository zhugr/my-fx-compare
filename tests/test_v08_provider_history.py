import http.client
import json
import sqlite3
import threading
import unittest
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from local_dashboard.fee_engine import fee_adjusted_amount
from local_dashboard.issuer_policies import issuer_policy
from local_dashboard.provider_history import History, HistoryInput
from local_dashboard.server import DashboardServer


NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
CARD = dict(date='2026-12-16', source='JPY', target='MYR', amount='1000',
            mode='spending', method='card_purchase', evidence='settled_transaction')


def observed(product='tng_everyday', amount='25', fee='0'):
    return dict(CARD, product=product, observed_amount=amount, separate_fee=fee, confirm=True)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / '.data' / 'test.sqlite3'
        self.history = History(self.path, lambda: NOW)

    def test_storage_migration_restart_and_duplicate(self):
        self.assertEqual(self.history.run(CARD)['rows'], [])
        self.assertFalse(self.path.exists())
        self.history.run(observed(), save=True)
        self.history.run(dict(observed(), amount='1000.00'), save=True)
        rows = History(self.path, lambda: NOW).run(CARD)['rows']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['effective_rate'], '0.025')
        self.assertFalse(rows[0]['publishable'])

    def test_compare_final_totals_and_separate_tng_products(self):
        self.history.run(observed(amount='24', fee='2'), save=True)
        result = self.history.run(observed('tng_travel'), save=True)
        self.assertEqual([(row['product'], row['total']) for row in result['rows']],
                         [('tng_travel', '25'), ('tng_everyday', '26')])

    def test_no_cross_context_or_unsubstantiated_observations(self):
        for invalid in (dict(observed(), confirm=False), dict(observed(), environment='sandbox'),
                        observed('youtrip_wallet'), observed(fee='NaN'), dict(observed(), date='2026-12-18')):
            with self.subTest(invalid=invalid), self.assertRaises(HistoryInput):
                self.history.run(invalid, save=True)
        self.history.run(observed(), save=True)
        for changes in (dict(amount='2000'), dict(date='2026-12-17'), dict(evidence='provider_quote'),
                        dict(source='MYR', target='JPY')):
            self.assertEqual(self.history.run(dict(CARD, **changes))['rows'], [])

    def test_myr_card_billing_protects_comparison_without_removing_legacy_rows(self):
        self.history.run(observed(), save=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE provider_observations SET target='SGD'")
        with self.assertRaises(HistoryInput):
            self.history.run(dict(observed(), target='SGD'), save=True)
        result = self.history.run(dict(observed('wise_card'), target='SGD'), save=True)
        self.assertEqual([row['product'] for row in result['rows']], ['wise_card'])
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM provider_observations').fetchone()[0], 2)

    def test_wallet_exchange_deducts_only_explicit_separate_fee(self):
        result = self.history.run(dict(observed('youtrip_wallet', '1000', '3.2'),
            source='MYR', target='JPY', amount='25', mode='exchange', method='wallet'), save=True)
        self.assertEqual(result['rows'][0]['total'], '996.8')
        self.assertEqual(fee_adjusted_amount('spending', Decimal(100), percent=Decimal('1.2')), Decimal('101.2'))
        with self.assertRaises(ValueError):
            fee_adjusted_amount('exchange', Decimal(1), fixed=Decimal(1))

    def test_all_in_amount_has_no_second_fee_and_history_carries_user_provenance(self):
        inclusive = self.history.run(observed(amount='26'), save=True)
        row, = inclusive['rows']
        self.assertEqual((row['total'], row['effective_rate'], row['provenance']), ('26', '0.026', 'user_observation'))
        gross = self.history.run(observed('tng_travel', amount='24', fee='2'), save=True)
        self.assertEqual([row['total'] for row in gross['rows']], ['26', '26'])

    def test_issuer_policy_revision_and_date_boundary(self):
        old = issuer_policy('gxbank', 'JPY', 'MYR', '2026-12-09', 'spending')
        new = issuer_policy('gxbank', 'JPY', 'MYR', '2026-12-17', 'spending')
        self.assertNotEqual(old['source_url'], new['source_url'])
        self.assertEqual((new['fee_percent'], new['waiver_until']), ('0', '2027-03-31'))
        self.assertIsNone(issuer_policy('gxbank', 'JPY', 'MYR', '2026-12-18', 'spending')['fee_percent'])
        self.assertIsNone(issuer_policy('gxbank', 'JPY', 'MYR', '2027-04-01', 'spending')['fee_percent'])
        tng = issuer_policy('tng', 'JPY', 'MYR', '2026-12-17', 'spending')
        self.assertEqual([row['fee_percent'] for row in tng['products']], ['0', '0'])
        self.assertTrue(tng['waiver_until_notice'])
        self.assertIsNone(issuer_policy('tng', 'JPY', 'MYR', '2026-12-18', 'spending')['fee_percent'])

    def test_http_history_does_not_use_sandbox_budget_and_requires_token(self):
        with DashboardServer(('127.0.0.1', 0), history_path=self.path) as server:
            server.history.now = lambda: NOW
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def post(token, body=None):
                conn = http.client.HTTPConnection(*server.server_address, timeout=3)
                try:
                    conn.request('POST', '/api/provider-history/save', body or json.dumps(observed()), {
                        'Content-Type':'application/json', 'Origin':server.origin, 'X-Dashboard-Token':token,
                    })
                    response = conn.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    conn.close()
            try:
                self.assertEqual(post('invalid')[0], 403)
                duplicate = json.dumps(observed())[:-1] + ', "confirm": true}'
                self.assertEqual(post(server.token, duplicate)[0], 400)
                self.assertFalse(self.path.exists())
                with patch.object(server.gateway, 'reserve') as reserve:
                    status, body = post(server.token)
                    self.assertEqual((status, body['environment'], body['publishable']), (200, 'local_history', False))
                    reserve.assert_not_called()
            finally:
                server.shutdown()
                thread.join()
