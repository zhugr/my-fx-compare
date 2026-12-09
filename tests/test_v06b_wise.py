import unittest
from unittest.mock import Mock, patch
from copy import deepcopy
from wise_sandbox import adapter as a
from visa_mastercard_sandbox.models import FxError

RATE=[{'source':'MYR','target':'JPY','rate':35,'time':'2026-12-04T00:00:00Z'}]
PREVIEW={'sourceCurrency':'MYR','targetCurrency':'JPY','sourceAmount':1000,'rate':35,'createdTime':'2026-12-04T00:00:00Z','rateExpirationTime':'2026-12-04T00:30:00Z','paymentOptions':[{'disabled':False,'payIn':'BANK_TRANSFER','payOut':'BANK_TRANSFER','sourceAmount':1000,'targetAmount':34650,'price':{'total':{'value':{'amount':10,'currency':'MYR'}}}}]}
class WiseTests(unittest.TestCase):
    def test_rate(self):
        q=a.parse_rate(RATE,'MYR','JPY'); self.assertEqual(q['rate'],'35'); self.assertFalse(q['publishable']); self.assertFalse(q['rankable'])
    def test_wrong_pair(self):
        with self.assertRaises(FxError): a.parse_rate(RATE,'JPY','MYR')
    def test_invalid_rate(self):
        for value in ('NaN','Infinity',0,-1,True):
            with self.subTest(value=value), self.assertRaises(FxError): a.parse_rate([dict(RATE[0],rate=value)],'MYR','JPY')
    def test_preview(self):
        q=a.parse_preview(PREVIEW,'MYR','JPY','1000'); self.assertEqual(q['options'][0]['total_price'],'10'); self.assertFalse(q['card_quote']); self.assertFalse(q['rankable'])
    def test_disabled(self):
        d=deepcopy(PREVIEW); d['paymentOptions'][0]['disabled']=True
        with self.assertRaises(FxError): a.parse_preview(d,'MYR','JPY','1000')
    def test_missing_price(self):
        d=deepcopy(PREVIEW); del d['paymentOptions'][0]['price']
        with self.assertRaises(FxError): a.parse_preview(d,'MYR','JPY','1000')
    def test_amount_mismatch(self):
        with self.assertRaises(FxError): a.parse_preview(PREVIEW,'MYR','JPY','999')
    def test_no_auth_preview(self):
        s=Mock(); s.request.return_value.status_code=200; s.request.return_value.json.return_value=PREVIEW
        with patch.object(a,'load_local_env'): a.transfer_preview('MYR','JPY','1000',session=s)
        args,kw=s.request.call_args; self.assertEqual(args,('POST',a.BASE+'/quotes')); self.assertNotIn('Authorization',kw['headers']); self.assertFalse(kw['allow_redirects']); s.request.assert_called_once()
    def test_no_token(self):
        with patch.object(a,'load_local_env'),patch.dict(a.os.environ,{'WISE_SANDBOX_TOKEN':''}),self.assertRaises(FxError): a.current_rate('MYR','JPY')
    def test_token_rate(self):
        s=Mock();s.request.return_value.status_code=200;s.request.return_value.json.return_value=RATE
        with patch.object(a,'load_local_env'),patch.dict(a.os.environ,{'WISE_SANDBOX_TOKEN':'test-secret'}): q=a.current_rate('MYR','JPY',session=s)
        self.assertEqual(s.request.call_args.args,('GET',a.BASE+'/rates'));self.assertNotIn('test-secret',str(q))
    def test_redirect_rejected(self):
        s=Mock();s.request.return_value.status_code=302
        with patch.object(a,'load_local_env'),self.assertRaises(FxError): a.transfer_preview('MYR','JPY','1000',session=s)
        s.request.assert_called_once()
    def test_production_block(self):
        s=Mock()
        with patch.object(a,'load_local_env',side_effect=FxError('blocked')),self.assertRaises(FxError): a.transfer_preview('MYR','JPY','1000',session=s)
        s.request.assert_not_called()
    def test_invalid_input(self):
        s=Mock()
        for amount in ('0','NaN','1.001','100001'):
            with self.assertRaises(FxError): a.transfer_preview('MYR','JPY',amount,session=s)
        s.request.assert_not_called()
