import unittest
from decimal import Decimal
from visa_mastercard_sandbox.models import FxRequest, FxError, FxBusinessError, FxSchemaError
from visa_mastercard_sandbox.visa import parse_visa, NUMERIC_CODES
from visa_mastercard_sandbox.mastercard import parse_mastercard

class AdapterTests(unittest.TestCase):
    def test_visa_sandbox_fixture(self):
        req=FxRequest('MYR','JPY',Decimal('1000'))
        q=parse_visa({'rateProductCode':'A','conversionRate':30.51352,'destinationAmount':30514},req)
        self.assertEqual(q.rate,Decimal('30.51352'))
        self.assertEqual(q.target_amount,Decimal('30514'))
        self.assertFalse(q.summary()['publishable'])
        self.assertEqual(q.environment,'sandbox')

    def test_mastercard_sandbox_fixture(self):
        req=FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        q=parse_mastercard({'data':{'rateDate':'2026-12-04','mastercard':{
            'mastercardConvRateExclAllFees':0.0288192,
            'crdhldBillAmtExclAllFees':28.8192,
            'mastercardFxRateDate':'2026-12-04'}}},req)
        self.assertEqual(q.rate,Decimal('0.0288192'))
        self.assertEqual(q.target_amount,Decimal('28.8192'))
        self.assertEqual(q.rate_date,'2026-12-04')
        self.assertFalse(q.summary()['publishable'])

    def test_mastercard_business_401_with_http_200(self):
        req=FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        with self.assertRaises(FxBusinessError):
            parse_mastercard({'data':{'errorCode':401,'errorMessage':'outside historical range'}},req)

    def test_rate_date_must_match(self):
        req=FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        with self.assertRaises(FxBusinessError):
            parse_mastercard({'data':{'rateDate':'2026-12-03','mastercard':{
                'mastercardFxRateDate':'2026-12-03','mastercardConvRateExclAllFees':0.02,
                'crdhldBillAmtExclAllFees':20}}},req)

    def test_invalid_rates_fail_closed(self):
        req=FxRequest('MYR','JPY',Decimal('1000'))
        for invalid in (0,-1,'NaN',None,'Infinity'):
            with self.subTest(invalid=invalid),self.assertRaises(FxSchemaError):
                parse_visa({'conversionRate':invalid,'destinationAmount':10},req)

    def test_visa_wrong_product(self):
        req=FxRequest('MYR','JPY',Decimal('1000'))
        with self.assertRaises(FxSchemaError):
            parse_visa({'rateProductCode':'BANK','conversionRate':30,'destinationAmount':30000},req)

    def test_input_validation(self):
        for source,target,amount,day in [('MYR','MYR',Decimal(1),None),('MY','JPY',Decimal(1),None),
                                         ('MYR','JPY',Decimal(-1),None),('MYR','JPY',Decimal(1),'2026-02-30')]:
            with self.subTest(source=source,target=target,day=day), self.assertRaises(FxError):
                FxRequest(source,target,amount,day)

    def test_numeric_code_mapping(self):
        self.assertEqual(NUMERIC_CODES['MYR'],'458')
        self.assertEqual(NUMERIC_CODES['JPY'],'392')

if __name__=='__main__':
    unittest.main()
