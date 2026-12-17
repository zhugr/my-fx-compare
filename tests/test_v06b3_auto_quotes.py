import http.client
import json
import threading
import unittest
from datetime import datetime, timezone, timedelta
from copy import deepcopy
from unittest.mock import Mock, patch
from local_dashboard import auto_quotes as aq, server
from visa_mastercard_sandbox.models import FxTransportError
from test_v06b2_wise_validation import Q, NOW

D=dict(source='MYR',target='JPY',amount='1000',date='2026-12-09',mode='exchange',refresh=False)

def card(data):
    return dict(provider=data['provider'],source=data['source'],target=data['target'],source_amount=data['amount'],environment='SANDBOX - TEST DATA ONLY',publishable=False,rate_target_per_source='38.5',target_amount='38500',rate_date=data['date'] or 'not reported')

class AutoTests(unittest.TestCase):
    def setUp(self):
        self.tick=0;self.now=NOW;self.engine=aq.Engine(lambda:self.tick,lambda:self.now)
        self.guard=Mock();self.card=Mock(side_effect=card)
        self.patcher=patch.object(aq.adapter,'transfer_preview',return_value=deepcopy(Q));self.wise=self.patcher.start();self.addCleanup(self.patcher.stop)
    def runq(self,**kw):return self.engine.run(dict(D,**kw),self.card,self.guard)
    def test_all_six_and_provenance(self):
        r=self.runq();self.assertEqual([x['provider'] for x in r['rows']],list(aq.PROVIDERS));self.assertEqual([x['status'] for x in r['rows']],['UNAVAILABLE','SANDBOX','SANDBOX','SANDBOX','UNAVAILABLE','UNAVAILABLE']);self.assertFalse(r['rankable']);self.assertFalse(r['publishable']);self.assertEqual(self.card.call_count,2);self.wise.assert_called_once();self.assertEqual(r['rows'][1]['quote']['options'][0]['received'],'38254')
    def test_history_never_requests_current_only(self):
        r=self.runq(date='2026-12-04');self.wise.assert_not_called();self.card.assert_called_once();self.assertEqual(self.card.call_args.args[0]['provider'],'mastercard');self.assertEqual(r['rows'][3]['status'],'UNAVAILABLE')
    def test_spending_excludes_transfer(self):
        r=self.runq(mode='spending');self.wise.assert_not_called();self.assertEqual(r['rows'][1]['status'],'UNAVAILABLE');self.assertEqual(self.card.call_count,2)
    def test_unsupported_pair(self):
        r=self.runq(target='TWD');self.wise.assert_not_called();self.card.assert_not_called();self.assertTrue(all(x['status']=='UNAVAILABLE' for x in r['rows']))
    def test_cache_and_refresh(self):
        self.runq();self.assertTrue(self.runq(amount='1000.00')['cached']);self.assertEqual(self.card.call_count,2);self.assertFalse(self.runq(refresh=True)['cached']);self.assertEqual(self.card.call_count,4)
    def test_cache_ttl(self):
        self.runq();self.tick=61;self.assertFalse(self.runq()['cached']);self.assertEqual(self.card.call_count,4)
    def test_display_deadline_exists_for_cached_card_response(self):
        first = self.runq()['rows'][2]['display_until']
        self.tick += 15
        self.now += timedelta(seconds=15)
        self.assertEqual(self.runq()['rows'][2]['display_until'], first)
        self.assertEqual(first, (NOW + timedelta(seconds=aq.TTL)).isoformat())
    def test_current_visa_preview_cannot_be_served_after_malaysia_midnight(self):
        self.now = datetime(2026, 12, 9, 15, 59, 50, tzinfo=timezone.utc)
        visa = self.runq(mode='spending')['rows'][3]
        self.assertEqual(datetime.fromisoformat(visa['display_until']), self.now + timedelta(seconds=10))
        self.tick += 11
        self.now += timedelta(seconds=11)
        self.assertEqual(self.runq(mode='spending')['rows'][3]['status'], 'UNAVAILABLE')
    def test_wise_expiry_shortens_cache(self):
        q=deepcopy(Q);q['rate_expires_at']=(self.now+timedelta(seconds=5)).isoformat();self.wise.return_value=q;self.runq();self.tick=6;self.now+=timedelta(seconds=6);r=self.runq();self.assertFalse(r['cached']);self.assertEqual(r['rows'][1]['status'],'REVIEW')
    def test_provider_failure_isolated(self):
        self.wise.side_effect=FxTransportError('secret payload');r=self.runq();self.assertEqual(r['rows'][1]['status'],'BLOCKED');self.assertEqual(r['rows'][2]['status'],'SANDBOX');self.assertNotIn('secret payload',str(r));self.assertFalse(self.runq()['cached'])
    def test_bad_card_provenance_rejected(self):
        self.card.side_effect=lambda d:dict(card(d),publishable=True);r=self.runq();self.assertEqual(r['rows'][2]['status'],'ERROR');self.assertNotIn('quote',r['rows'][2])
    def test_bad_card_date_rejected(self):
        self.card.side_effect=lambda d:dict(card(d),rate_date='2026-12-01');self.assertEqual(self.runq()['rows'][2]['status'],'ERROR')
    def test_budget(self):
        for i in range(4):self.runq(refresh=True)
        r=self.runq(refresh=True);self.assertEqual(self.wise.call_count+self.card.call_count,12);self.assertEqual(r['rows'][2]['status'],'RATE_LIMIT');self.tick=61;self.assertEqual(self.runq(refresh=True)['rows'][2]['status'],'SANDBOX')
    def test_guard_before_cache(self):
        self.runq();self.guard.side_effect=RuntimeError('blocked');self.assertRaises(RuntimeError,self.runq);self.wise.assert_called_once()
    def test_invalid_input_no_provider(self):
        for changes in ({'amount':'NaN'},{'amount':'1.001'},{'date':'2026-12-10'},{'date':'2026-02-30'},{'refresh':1},{'source':[]},{'target':'MYR'},{'mode':'other'},{'url':'https://example.com'}):
            with self.subTest(changes=changes),self.assertRaises(aq.AutoInput):self.runq(**changes)
        self.card.assert_not_called();self.wise.assert_not_called()
    def test_failed_refresh_does_not_return_old_cache(self):
        self.runq();self.wise.side_effect=FxTransportError('blocked');self.runq(refresh=True);self.assertEqual(self.runq()['rows'][1]['status'],'BLOCKED')
    def test_cached_copy_isolation(self):
        r=self.runq();r['rows'][1]['quote']['options'].clear();self.assertTrue(self.runq()['rows'][1]['quote']['options'])

class AutoHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=server.DashboardServer(('127.0.0.1',0));cls.t=threading.Thread(target=cls.s.serve_forever,daemon=True);cls.t.start()
    @classmethod
    def tearDownClass(cls):cls.s.shutdown();cls.s.server_close();cls.t.join()
    def request(self,method,path,data=None,**headers):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=3)
        try:
            h={'Origin':self.s.origin,'X-Dashboard-Token':self.s.token,'Content-Type':'application/json'};h.update(headers);c.request(method,path,None if data is None else json.dumps(data),h);r=c.getresponse();return r.status,r.read()
        finally:c.close()
    def test_auto_routes_and_page(self):
        with patch.object(self.s.auto_engine,'run') as run:
            code,html=self.request('GET','/');self.assertEqual(code,200);self.assertIn(b'id="autoTab"',html);self.assertIn(b'id="quoteRows"',html);self.assertIn(b'/assets/auto-quotes.js',html);self.assertEqual(self.request('GET','/assets/auto-quotes.js')[0],200);self.assertEqual(self.request('GET','/local_dashboard/auto_quotes.py')[0],404);run.assert_not_called()
    def test_auto_post_security(self):
        with patch.object(self.s.auto_engine,'run',return_value={'test':True}) as run:
            self.assertEqual(self.request('POST','/api/auto-quotes',D,Origin='https://evil.invalid')[0],403);self.assertEqual(self.request('POST','/api/auto-quotes',D,**{'X-Dashboard-Token':'wrong'})[0],403);run.assert_not_called();code,b=self.request('POST','/api/auto-quotes',D);self.assertEqual(code,200);self.assertFalse(json.loads(b)['publishable']);run.assert_called_once()
    def test_wise_validation_requires_confirmation(self):
        with patch('wise_sandbox_validation.run') as run,patch.object(server,'assert_safe_location'):
            self.assertEqual(self.request('POST','/api/wise-validation',{})[0],400);run.assert_not_called();run.return_value=[('PASS',str(i),[]) for i in range(7)];code,b=self.request('POST','/api/wise-validation',{'confirm':True});self.assertEqual(code,200);self.assertTrue(json.loads(b)['result']['complete_pass'])
    def test_public_files_exclude_auto(self):
        from scripts.build_pages import build, verify
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'public';build(server.ROOT,out);verify(out);self.assertEqual(len([p for p in out.rglob('*') if p.is_file()]),6);self.assertNotIn(b'auto-quotes',(out/'index.html').read_bytes());self.assertNotIn(b'X-Dashboard-Token',(out/'app.js').read_bytes())
