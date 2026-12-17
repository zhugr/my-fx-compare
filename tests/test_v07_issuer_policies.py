import unittest
from local_dashboard.issuer_policies import issuer_policy, WALLETS

class PolicyTests(unittest.TestCase):
    def test_gx_current_waiver(self):
        p=issuer_policy('gxbank','JPY','MYR','2026-12-09','spending')
        self.assertEqual((p['fee_percent'],p['standard_fee_percent'],p['waiver_until']),('0','1.2','2026-12-31'))
    def test_gx_historical_unknown(self):
        self.assertIsNone(issuer_policy('gxbank','JPY','MYR','2026-10-12','spending')['fee_percent'])
    def test_gx_future_unknown(self):
        self.assertIsNone(issuer_policy('gxbank','JPY','MYR','2027-01-01','spending')['fee_percent'])
    def test_gx_exchange_not_card(self):
        self.assertIsNone(issuer_policy('gxbank','MYR','JPY','2026-12-09','exchange')['fee_percent'])
    def test_gx_wrong_billing_currency(self):
        self.assertIsNone(issuer_policy('gxbank','JPY','SGD','2026-12-09','spending')['fee_percent'])
    def test_tng_both_cards(self):
        p=issuer_policy('tng','JPY','MYR','2026-12-09','spending'); self.assertEqual(p['fee_percent'],'0'); self.assertIn('Everyday / Travel',p['product'])
    def test_tng_exchange(self):
        self.assertIsNone(issuer_policy('tng','MYR','JPY','2026-12-09','exchange')['fee_percent'])
    def test_youtrip_wallets(self):
        self.assertEqual(len(WALLETS),18); self.assertIn('AED',WALLETS); self.assertNotIn('KRW',WALLETS)
    def test_youtrip_fee_only(self):
        self.assertEqual(issuer_policy('youtrip','MYR','JPY','2026-12-09','exchange')['fee_percent'],'0')
    def test_youtrip_unsupported(self):
        self.assertIsNone(issuer_policy('youtrip','MYR','KRW','2026-12-09','exchange')['fee_percent'])
    def test_all_no_quote(self):
        for provider in ('youtrip','tng','gxbank'):
            p=issuer_policy(provider,'JPY','MYR','2026-12-09','spending'); self.assertFalse(p['quote_available']);self.assertFalse(p['rankable']);self.assertFalse(p['publishable']);self.assertNotIn('rate',p);self.assertNotIn('received',p)
    def test_unknown_provider(self):
        with self.assertRaises(ValueError): issuer_policy('wise','JPY','MYR','2026-12-09','spending')
