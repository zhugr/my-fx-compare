import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from copy import deepcopy
import wise_sandbox_validation as v
from visa_mastercard_sandbox.models import FxTransportError

NOW=datetime(2026,12,9,2,39,tzinfo=timezone.utc)
CASE=v.CASES[0]
Q=dict(provider='wise',environment='sandbox',publishable=False,rankable=False,card_quote=False,product='transfer_preview_test',source='MYR',target='JPY',source_amount='1000',rate='38.8609',created_at='2026-12-09T02:38:16+00:00',rate_expires_at='2026-12-10T02:38:16+00:00',options=[dict(pay_in='FPX',pay_out='BANK_TRANSFER',total_price='15.63',price_currency='MYR',target_amount='38254')])
class Tests(unittest.TestCase):
    def test_observed_sample(self): self.assertEqual(len(v.verify(Q,CASE,NOW)),1)
    def test_flags(self):
        for k in ('publishable','rankable','card_quote'):
            for value in (True,0,None):
                with self.subTest(k=k,value=value),self.assertRaises(v.CheckError): v.verify(dict(Q,**{k:value}),CASE,NOW)
    def test_pair_amount(self):
        for change in ({'source':'USD'},{'target':'USD'},{'source_amount':'999'},{'environment':'production'}):
            with self.assertRaises(v.CheckError): v.verify(dict(Q,**change),CASE,NOW)
    def test_expiry_order(self):
        with self.assertRaises(v.CheckError): v.verify(dict(Q,rate_expires_at=Q['created_at']),CASE,NOW)
    def test_expired(self):
        with self.assertRaises(v.ReviewError): v.verify(Q,CASE,datetime(2026,12,11,tzinfo=timezone.utc))
    def test_bad_fee(self):
        for fee in ('-1','NaN','1000','Infinity'):
            q=deepcopy(Q); q['options'][0]['total_price']=fee
            with self.assertRaises(v.CheckError): v.verify(q,CASE,NOW)
    def test_fee_currency(self):
        q=deepcopy(Q);q['options'][0]['price_currency']='JPY'
        with self.assertRaises(v.CheckError): v.verify(q,CASE,NOW)
    def test_arithmetic_review(self):
        q=deepcopy(Q);q['options'][0]['target_amount']='100'
        with self.assertRaises(v.ReviewError): v.verify(q,CASE,NOW)
    def test_all_options_checked(self):
        q=deepcopy(Q);q['options'].append(dict(q['options'][0],target_amount='0'))
        with self.assertRaises(v.CheckError): v.verify(q,CASE,NOW)
    def test_cap_and_no_retry(self):
        p=Mock(side_effect=FxTransportError('private'))
        rows=v.run(preview=p,clock=lambda:NOW);self.assertEqual(p.call_count,7);self.assertEqual([c.args for c in p.call_args_list],list(v.CASES));self.assertTrue(all(r[0]=='BLOCKED' for r in rows));self.assertNotIn('private',str(rows))
    def test_offline_default(self):
        with patch('sys.argv',['wise_sandbox_validation.py']),patch.object(v.adapter,'transfer_preview') as p:
            self.assertEqual(v.main(),0);p.assert_not_called()
    def test_complete_matrix(self):
        def preview(s,t,a):
            return dict(Q,source=s,target=t,source_amount=a,rate='1.00',options=[dict(pay_in='BANK_TRANSFER',pay_out='BANK_TRANSFER',total_price='0',price_currency=s,target_amount=a)])
        self.assertEqual([r[0] for r in v.run(preview=preview,clock=lambda:NOW)],['PASS']*7)
