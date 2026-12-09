import unittest
from datetime import datetime,timezone
from unittest.mock import Mock
from local_dashboard.auto_quotes import Engine
from visa_mastercard_sandbox.models import FxBusinessError,FxTransportError

class DiagnosticTests(unittest.TestCase):
    def check(self,exc,code):
        engine=Engine(wall=lambda:datetime(2026,12,9,2,tzinfo=timezone.utc))
        query=Mock(side_effect=exc)
        result=engine.run(dict(source='MYR',target='JPY',amount='1000',date='2026-12-04',mode='exchange',refresh=False),query,lambda:None)
        row=next(r for r in result['rows'] if r['provider']=='mastercard')
        self.assertEqual(row['status'],'BLOCKED')
        self.assertEqual(row['error_code'],code)
        self.assertNotIn('secret',str(row))
        self.assertNotIn('quote',row)
        query.assert_called_once()
        self.assertEqual(query.call_args.args[0]['date'],'2026-12-04')
        return row
    def test_business(self):self.assertEqual(self.check(FxBusinessError('secret'),'PROVIDER_REJECTED')['diagnostic_date'],'2026-12-04')
    def test_auth(self):self.check(FxTransportError('Mastercard: HTTP 401 (secret)'),'AUTH')
    def test_access(self):self.check(FxTransportError('Mastercard: HTTP 403 (secret)'),'ACCESS')
    def test_limit(self):self.check(FxTransportError('Mastercard: HTTP 429 (secret)'),'PROVIDER_LIMIT')
    def test_network(self):self.check(FxTransportError('secret'),'NETWORK')
