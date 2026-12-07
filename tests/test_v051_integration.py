"""Local integration regression: no provider calls, no real credentials."""
import http.client
import json
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from local_dashboard import server as app

class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=app.DashboardServer(('127.0.0.1',0))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()
    def get(self,path):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            c.request('GET',path); r=c.getresponse(); return r.status,dict(r.getheaders()),r.read()
        finally: c.close()
    def test_original_main_page_with_isolated_panel(self):
        code,h,body=self.get('/')
        self.assertEqual(code,200)
        for marker in (b'id="quoteRows"',b'id="historyChart"',b'id="exchangeMode"',b'id="spendingMode"',b'id="localSandbox"',b'/api-management',b'id="localVisa"',b'id="localMC"'):
            self.assertIn(marker,body)
        self.assertEqual(self.get('/index.html')[2],body)
        self.assertIn(self.server.token.encode(),body)
        self.assertIn('https://api.frankfurter.dev',h['Content-Security-Policy'])
        self.assertNotIn(b'localSandbox',(app.ROOT/'index.html').read_bytes())
    def test_original_assets_byte_identical(self):
        for name in ('app.js','style.css','favicon.svg','docs/data-sources.md'):
            code,_,body=self.get('/'+name)
            self.assertEqual(code,200);self.assertEqual(body,(app.ROOT/name).read_bytes())
    def test_management_keeps_strict_csp(self):
        code,h,body=self.get('/api-management')
        self.assertEqual(code,200); self.assertIn(b'Local API Lab',body)
        self.assertIn(b'href="/"',body);self.assertIn(self.server.token.encode(),body)
        self.assertNotIn('frankfurter',h['Content-Security-Policy'])
        self.assertNotIn('unsafe-inline',h['Content-Security-Policy'])
    def test_local_assets_allowlisted(self):
        for path in ('/assets/compare-local.js','/assets/compare-local.css'):
            self.assertEqual(self.get(path)[0],200)
        for path in ('/.env','/.git/config','/.secrets/visa/cert.pem','/local_dashboard/server.py','/assets/compare-panel.html','/requirements.txt','/assets/../.env','/%2eenv','/index.html?foo=bar'):
            self.assertEqual(self.get(path)[0],404)
    def test_no_network_on_page_get(self):
        with patch.object(app,'query') as q,patch.object(app,'validation') as v,patch.object(app,'status') as s:
            for path in ('/','/api-management','/assets/compare-local.js'):
                self.assertEqual(self.get(path)[0],200)
            q.assert_not_called();v.assert_not_called();s.assert_not_called()
    def test_bridge_does_not_write_quote_inputs_or_storage(self):
        source=(app.ASSETS/'compare-local.js').read_text(encoding='utf-8')
        for marker in ('localStorage','sessionStorage','rate-mastercard','rate-visa','quoteRows','rankQuotes','writeLocal','innerHTML'):
            self.assertNotIn(marker,source)
        self.assertIn("q.publishable!==false",source)
        self.assertIn("provider==='visa'?null:c.date",source)
        self.assertIn("spending?'to':'from'",source)
