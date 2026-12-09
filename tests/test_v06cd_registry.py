"""Registry and dashboard request policy: all network operations are mocked."""
import http.client
import json
import threading
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from local_dashboard.provider_registry import Gateway, CONNECTED, PolicyDenied, BudgetDenied, RegistryInput
from local_dashboard.auto_quotes import Engine
from local_dashboard import server
from test_v06b3_auto_quotes import D, card
from test_v06b2_wise_validation import Q, NOW

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.tick=0
        self.g=Gateway(lambda:self.tick)

    def test_registry_six_and_locked(self):
        r=self.g.snapshot()
        self.assertEqual([p['id'] for p in r['providers']],['youtrip','wise','mastercard','visa','tng','gxbank'])
        self.assertFalse(r['production_enabled']); self.assertFalse(r['publishable']); self.assertFalse(r['rankable'])
        self.assertEqual({p['id'] for p in r['providers'] if p['enabled']},CONNECTED)
        self.assertTrue(all(not p['rankable'] and not p['publishable'] for p in r['providers']))
        self.assertEqual(r['budget']['remaining'],12)

    def test_snapshot_isolation(self):
        r=self.g.snapshot(); r['providers'][1]['enabled']=False; r['budget']['remaining']=0
        self.assertTrue(self.g.enabled('wise'));self.assertEqual(self.g.snapshot()['budget']['remaining'],12)

    def test_production_always_denied(self):
        for e in ('production','live','Sandbox',None):
            with self.assertRaises(PolicyDenied): self.g.reserve({'wise':1},environment=e)
        self.assertEqual(self.g.snapshot()['budget']['remaining'],12)

    def test_unknown_or_unconnected_provider(self):
        for p in ('youtrip','tng','gxbank','unknown'):
            with self.assertRaises(PolicyDenied): self.g.reserve({p:1})

    def test_strict_settings_and_no_partial_changes(self):
        for d in ({'wise':False},{'wise':False,'visa':True,'mastercard':True,'production':True},dict(wise=False,visa=1,mastercard=True),dict(wise=False,visa='false',mastercard=True)):
            with self.assertRaises(RegistryInput): self.g.configure(d)
            self.assertTrue(self.g.enabled('wise'));self.assertEqual(self.g.revision,0)

    def test_disable_and_reenable(self):
        d=dict(wise=False,visa=True,mastercard=True);self.g.configure(d)
        self.assertEqual(self.g.revision,1)
        with self.assertRaises(PolicyDenied): self.g.reserve({'wise':1})
        self.g.configure(d);self.assertEqual(self.g.revision,1)
        self.g.configure(dict(d,wise=True));self.g.reserve({'wise':1});self.assertEqual(self.g.revision,2)

    def test_batch_atomic_when_disabled(self):
        self.g.configure(dict(wise=True,visa=False,mastercard=True))
        with self.assertRaises(PolicyDenied): self.g.reserve({'visa':3,'mastercard':4})
        self.assertEqual(self.g.snapshot()['budget']['reserved'],0)

    def test_budget_atomic_and_window(self):
        self.g.reserve({'wise':7});self.tick=10
        with self.assertRaises(BudgetDenied): self.g.reserve({'visa':3,'mastercard':3})
        self.assertEqual(self.g.snapshot()['budget']['remaining'],5)
        self.g.reserve({'visa':1});self.tick=60
        self.assertEqual(self.g.snapshot()['budget']['remaining'],11)
        self.tick=70;self.assertEqual(self.g.snapshot()['budget']['remaining'],12)

    def test_bad_counts(self):
        for c in ({},{'wise':0},{'wise':-1},{'wise':True},{'wise':13},{'visa':1.0}):
            with self.assertRaises(PolicyDenied):self.g.reserve(c)
        self.assertEqual(self.g.snapshot()['budget']['reserved'],0)

    def test_disabled_invalidates_cached_results(self):
        e=Engine(clock=lambda:self.tick,wall=lambda:NOW,gateway=self.g);q=Mock(side_effect=card)
        with patch('local_dashboard.auto_quotes.adapter.transfer_preview',return_value=Q) as w:
            self.assertEqual(e.run(D,q,lambda:None)['rows'][1]['status'],'SANDBOX')
            self.assertTrue(e.run(D,q,lambda:None)['cached'])
            self.g.configure(dict(wise=False,visa=True,mastercard=True))
            r=e.run(D,q,lambda:None);self.assertFalse(r['cached']);self.assertEqual(r['rows'][1]['status'],'DISABLED');self.assertNotIn('quote',r['rows'][1]);w.assert_called_once()

    def test_auto_uses_shared_budget(self):
        self.g.reserve({'wise':7,'visa':3,'mastercard':2})
        e=Engine(clock=lambda:self.tick,wall=lambda:NOW,gateway=self.g);q=Mock(side_effect=card)
        with patch('local_dashboard.auto_quotes.adapter.transfer_preview') as w:
            r=e.run(D,q,lambda:None)
            self.assertEqual([r['rows'][i]['status'] for i in (1,2,3)],['RATE_LIMIT']*3);w.assert_not_called();q.assert_not_called()

class RegistryHTTP(unittest.TestCase):
    def setUp(self):
        self.s=server.DashboardServer(('127.0.0.1',0)); self.t=threading.Thread(target=self.s.serve_forever,daemon=True);self.t.start()
        self.addCleanup(self.close)
        p=patch.object(server,'assert_safe_location');p.start();self.addCleanup(p.stop)

    def close(self):
        self.s.shutdown();self.s.server_close();self.t.join()

    def request(self,path,data=None,**overrides):
        c=http.client.HTTPConnection('127.0.0.1',self.s.server_port,timeout=3)
        try:
            h={'Origin':self.s.origin,'X-Dashboard-Token':self.s.token,'Content-Type':'application/json'};h.update(overrides)
            c.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),h);r=c.getresponse();return r.status,r.read()
        finally:c.close()

    def post(self,path,data,**h):
        code,b=self.request(path,data,**h);return code,json.loads(b)

    def test_read_registry_no_provider_calls(self):
        with patch.object(server,'query') as q,patch.object(server,'validation') as v:
            code,b=self.post('/api/provider-registry',{});self.assertEqual(code,200);self.assertEqual(b['result']['budget']['remaining'],12);self.assertFalse(b['result']['production_enabled']);q.assert_not_called();v.assert_not_called()

    def test_registry_auth_and_unknown_fields(self):
        d=dict(wise=False,visa=True,mastercard=True)
        self.assertEqual(self.post('/api/provider-settings',d,Origin='https://evil.invalid')[0],403)
        self.assertEqual(self.post('/api/provider-settings',d,**{'X-Dashboard-Token':'wrong'})[0],403)
        self.assertEqual(self.post('/api/provider-registry',{'environment':'production'})[0],400)
        self.assertEqual(self.post('/api/provider-settings',dict(d,production=True))[0],400)
        self.assertTrue(self.s.gateway.enabled('wise'))

    def test_disabled_individual_query_and_batch(self):
        self.assertEqual(self.post('/api/provider-settings',dict(wise=False,visa=False,mastercard=True))[0],200)
        req=dict(provider='visa',source='MYR',target='JPY',amount='1000',date=None)
        with patch.object(server,'query') as q,patch.object(server,'validation') as v,patch('wise_sandbox_validation.run') as w:
            self.assertEqual(self.post('/api/query',req)[0],403);q.assert_not_called()
            self.assertEqual(self.post('/api/validate',{'mode':'history'})[0],403);v.assert_not_called()
            self.assertEqual(self.post('/api/wise-validation',{'confirm':True})[0],403);w.assert_not_called()
        self.assertEqual(self.s.gateway.snapshot()['budget']['reserved'],0)

    def test_offline_allowed_when_all_disabled(self):
        self.post('/api/provider-settings',dict(wise=False,visa=False,mastercard=False))
        code,b=self.post('/api/validate',{'mode':'offline'});self.assertEqual(code,200);self.assertTrue(b['result']['complete_pass']);self.assertEqual(self.s.gateway.snapshot()['budget']['reserved'],0)

    def test_shared_budget_reserves_batch_and_blocks_next(self):
        with patch('wise_sandbox_validation.run',return_value=[('PASS',str(i),[]) for i in range(7)]) as w,patch.object(server,'validation') as v:
            self.assertEqual(self.post('/api/wise-validation',{'confirm':True})[0],200);w.assert_called_once()
            code,b=self.post('/api/validate',{'mode':'sandbox'});self.assertEqual(code,429);self.assertEqual(b['category'],'RATE_LIMIT');v.assert_not_called()
            self.assertEqual(self.s.gateway.snapshot()['budget']['remaining'],5)

    def test_failed_query_still_counted(self):
        from visa_mastercard_sandbox.models import FxTransportError
        req=dict(provider='visa',source='MYR',target='JPY',amount='1000',date=None)
        with patch.object(server,'query',side_effect=FxTransportError('private detail')):
            code,b=self.post('/api/query',req);self.assertEqual(code,502);self.assertNotIn('private detail',str(b));self.assertEqual(self.s.gateway.snapshot()['budget']['remaining'],11)

    def test_page_and_source_isolation(self):
        code,b=self.request('/api-management');self.assertEqual(code,200);self.assertIn(b'id="registryRows"',b)
        for path in ('/local_dashboard/provider_registry.py','/.env','/api/provider-registry'):
            self.assertEqual(self.request(path)[0],404)
        code,b=self.request('/');self.assertEqual(code,200);self.assertIn(b'id="autoTab"',b);self.assertIn(b'id="historyChart"',b)

if __name__=='__main__':unittest.main()
