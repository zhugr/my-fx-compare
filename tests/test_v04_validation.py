import unittest
from decimal import Decimal
from visa_mastercard_sandbox.models import FxRequest, FxSchemaError
from visa_mastercard_sandbox.visa import parse_visa
from visa_mastercard_sandbox.mastercard import parse_mastercard
from sandbox_fx_validation import check_offline, validate_quote, MAX_QUERIES

class ValidationTests(unittest.TestCase):
    def test_offline_matrix_passes(self):
        cases=check_offline()
        self.assertEqual(len(cases),8)
        self.assertTrue(all(item.status=='PASS' for item in cases),cases)

    def test_visa_jpy_rounding(self):
        req=FxRequest('MYR','JPY',Decimal('1000'))
        quote=parse_visa({'rateProductCode':'A','conversionRate':'30.51352','destinationAmount':30514},req)
        validate_quote(quote,req,require_date=False)

    def test_amount_inconsistent_rejected(self):
        req=FxRequest('MYR','JPY',Decimal('1000'))
        quote=parse_visa({'rateProductCode':'A','conversionRate':'30.51352','destinationAmount':30000},req)
        with self.assertRaises(FxSchemaError):
            validate_quote(quote,req,require_date=False)

    def test_card_date_mismatch_rejected(self):
        req=FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        with self.assertRaises(Exception):
            parse_mastercard({'data':{'mastercard':{'mastercardConvRateExclAllFees':'0.03','crdhldBillAmtExclAllFees':'30','mastercardFxRateDate':'2026-12-03'}}},req)

    def test_bounded_sandbox_calls(self):
        self.assertEqual(MAX_QUERIES,7)

    def test_no_secrets_in_report_template(self):
        for result in check_offline():
            self.assertNotIn('Authorization',result.detail)
            self.assertNotIn('privateKey-',result.detail)
            self.assertNotIn('consumer_key',result.detail)

if __name__=='__main__':
    unittest.main()
