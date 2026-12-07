"""Offline dashboard tests; all provider operations are mocked or fixture-only."""
import http.client
import json
import threading
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from local_dashboard import server as app
from visa_mastercard_sandbox.models import FxBusinessError, FxError, FxSchemaError
from visa_mastercard_sandbox.visa import parse_visa
from visa_mastercard_sandbox.mastercard import parse_mastercard
from sandbox_fx_validation import Check, check_offline

class DashboardTests(unittest.TestCase):
    def test_webroot_guard(self):
        self.assertFalse(app.outside_common_webroots(Path.home() / 'XAMPP/htdocs/project/my-fx-compare'))
        self.assertTrue(app.outside_common_webroots(Path.home() / 'Projects/my-fx-compare'))

    def test_valid_mastercard_request(self):
        p,r=app.make_request({'provider':'mastercard','source':'JPY','target':'MYR','amount':'1000.00','date':'2020-01-02'})
        self.assertEqual((p,r.amount,r.requested_date),('mastercard',Decimal('1000.00'),'2020-01-02'))

    def test_invalid_request_rejected(self):
        data={'provider':'visa','source':'MYR','target':'JPY','amount':'1000','date':None}
        for changes in ({'amount':'NaN'},{'amount':'1000000'},{'amount':'0'},{'amount':'1.001'},{'amount':12},{'source':'XXX'},{'target':'MYR'},{'date':'2020-01-02'},{'provider':'wise'},{'endpoint':'https://example.org'},{'provider':'mastercard'},{'provider':'mastercard','date':'2020-02-30'}):
            with self.subTest(changes=changes), self.assertRaises(app.InputError): app.make_request(dict(data,**changes))

    def test_visa_quote_reuses_adapter(self):
        data={'provider':'visa','source':'MYR','target':'JPY','amount':'1000','date':None}
        _,req=app.make_request(data)
        quote=parse_visa({'conversionRate':'30.51352','destinationAmount':'30514'},req)
        with patch.object(app,'provider_credentials',return_value=('cert','key','user','password')), patch.object(app.visa,'visa_quote',return_value=quote) as call:
            q=app.query(data); call.assert_called_once(); self.assertEqual(q['target_amount'],'30514'); self.assertFalse(q['publishable']); self.assertNotIn('password',str(q))

    def test_mastercard_quote_loads_key_once(self):
        data={'provider':'mastercard','source':'JPY','target':'MYR','amount':'1000','date':'2020-01-02'}
        _,req=app.make_request(data)
        quote=parse_mastercard({'data':{'mastercard':{'mastercardConvRateExclAllFees':'0.02','crdhldBillAmtExclAllFees':'20','mastercardFxRateDate':'2020-01-02'}}},req)
        with patch.object(app,'provider_credentials',return_value=('keyfile','consumer','password')), patch.object(app.mastercard,'load_mastercard_signing_key',return_value='mock-key') as load, patch.object(app.mastercard,'mastercard_quote',return_value=quote) as call:
            self.assertEqual(app.query(data)['rate_date'],'2020-01-02'); load.assert_called_once(); self.assertEqual(call.call_args.kwargs['signing_key'],'mock-key')

    def test_query_bad_response_not_returned(self):
        data={'provider':'visa','source':'MYR','target':'JPY','amount':'1000','date':None}
        _,req=app.make_request(data)
        quote=parse_visa({'conversionRate':'30','destinationAmount':'20'},req)
        with patch.object(app,'provider_credentials',return_value=('cert','key','user','password')), patch.object(app.visa,'visa_quote',return_value=quote), self.assertRaises(FxSchemaError): app.query(data)

    def test_status_does_not_call_providers(self):
        with patch.object(app,'provider_credentials',side_effect=[('a','b','c','d'),app.CredentialError('secret')]),patch.object(app.visa,'visa_quote') as v,patch.object(app.mastercard,'mastercard_quote') as m:
            self.assertEqual(app.status()['providers'],{'visa':'CONFIGURED','mastercard':'NOT READY'}); v.assert_not_called();m.assert_not_called()

    def test_offline_checks_never_network(self):
        with patch.object(app,'check_live') as live,patch.object(app,'provider_credentials') as creds:
            r=app.validation({'mode':'offline'}); self.assertTrue(r['complete_pass']);self.assertEqual(r['counts']['PASS'],8); live.assert_not_called();creds.assert_not_called()

    def test_incomplete_batch_not_passed(self):
        with patch.object(app,'check_live',return_value=[Check('visa_test','PASS','private diagnostic')]),patch.object(app,'provider_credentials'):
            r=app.validation({'mode':'history'});self.assertFalse(r['complete_pass']);self.assertEqual(r['expected'],15);self.assertNotIn('private diagnostic',str(r))

    def test_batch_blocked_when_offline_fails(self):
        with patch.object(app,'check_offline',return_value=[Check('fixture','FAIL','details')]),patch.object(app,'check_live') as live:
            self.assertFalse(app.validation({'mode':'history'})['complete_pass']);live.assert_not_called()

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=app.DashboardServer(('127.0.0.1',0));cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join()
    def request(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            conn.request(method,path,body=body,headers=headers or {});res=conn.getresponse();return res.status,dict(res.getheaders()),res.read()
        finally: conn.close()
    def post(self,path,data,**overrides):
        headers={'Origin':self.server.origin,'X-Dashboard-Token':self.server.token,'Content-Type':'application/json'};headers.update(overrides);return self.request('POST',path,json.dumps(data),headers)
    def test_html_and_assets_only(self):
        code,h,body=self.request('GET','/');self.assertEqual(code,200);self.assertIn(self.server.token.encode(),body);self.assertNotIn(b'__DASHBOARD_TOKEN__',body);self.assertEqual(h['Cache-Control'],'no-store');self.assertIn('frame-ancestors',h['Content-Security-Policy'])
        for path in ('/assets/dashboard.css','/assets/dashboard.js'):self.assertEqual(self.request('GET',path)[0],200)
        for path in ('/.env','/.secrets/mastercard/sbx_signing.p12','/.git/config','/../requirements.txt','/assets/../../.env','/api/query'):self.assertEqual(self.request('GET',path)[0],404)
    def test_wrong_host_rejected(self):
        self.assertEqual(self.request('GET','/',headers={'Host':'evil.invalid'})[0],403)
    def test_wrong_origin_and_token_rejected(self):
        with patch.object(app,'query') as q:
            self.assertEqual(self.post('/api/query',{},Origin='http://evil.invalid')[0],403);self.assertEqual(self.post('/api/query',{},**{'X-Dashboard-Token':'wrong'})[0],403);q.assert_not_called()
    def test_offline_endpoint(self):
        with patch.object(app,'check_live') as live:
            code,_,raw=self.post('/api/validate',{'mode':'offline'});data=json.loads(raw);self.assertEqual(code,200);self.assertFalse(data['publishable']);self.assertTrue(data['result']['complete_pass']);live.assert_not_called()
    def test_busy_endpoint_rejected(self):
        with self.server.operation_lock:
            self.assertEqual(self.post('/api/status',{})[0],409)
    def test_error_detail_suppressed(self):
        with patch.object(app,'query',side_effect=FxBusinessError('secret error')):
            code,_,raw=self.post('/api/query',{});self.assertEqual(code,422);self.assertNotIn(b'secret error',raw)
    def test_no_cors(self):
        code,h,_=self.request('OPTIONS','/api/query',headers={'Origin':'http://evil.invalid'});self.assertEqual(code,405);self.assertNotIn('Access-Control-Allow-Origin',h)
    def test_malformed_body(self):
        code,_,_=self.request('POST','/api/query','{',{'Origin':self.server.origin,'X-Dashboard-Token':self.server.token,'Content-Type':'application/json'});self.assertEqual(code,400)

if __name__=='__main__': unittest.main()
