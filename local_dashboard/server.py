"""Loopback-only developer dashboard. Never serves the repository as static files."""
from __future__ import annotations
import hmac
import json
import re
import secrets
import socket
import threading
from time import monotonic
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from visa_mastercard_sandbox import credentials, mastercard, visa
from visa_mastercard_sandbox.models import FxRequest, FxError, FxBusinessError, FxSchemaError, FxTransportError
from sandbox_fx_validation import check_offline, check_live, validate_quote
from local_dashboard.auto_quotes import Engine, AutoInput, MYT
from local_dashboard.provider_history import History, HistoryInput
from local_dashboard.provider_registry import Gateway, PolicyDenied, BudgetDenied, RegistryInput

ROOT = Path(__file__).resolve().parent.parent
ASSETS = Path(__file__).resolve().parent
HOST = '127.0.0.1'
PORT = 5050
MAX_BODY = 4096
CURRENCIES = tuple(sorted(visa.NUMERIC_CODES))
AMOUNT = re.compile(r'[0-9]{1,6}(?:\.[0-9]{1,2})?\Z')
PUBLIC_DIRS = {'htdocs', 'wwwroot', 'public_html'}


def outside_common_webroots(path):
    return not PUBLIC_DIRS.intersection(p.lower() for p in Path(path).resolve().parts)


def assert_safe_location():
    if not outside_common_webroots(ROOT):
        raise RuntimeError('Move the complete project, including local credentials, outside Apache htdocs/wwwroot/public_html first.')
    for path in (ROOT / '.env', ROOT / '.secrets'):
        if not outside_common_webroots(path):
            raise RuntimeError('Local credential path resolves into a common web document root.')
    # Existing credential module allows absolute paths: check those too.
    credentials.load_local_env()
    import os
    for name in ('VISA_CERT_PATH', 'VISA_KEY_PATH', 'MASTERCARD_KEYSTORE_PATH'):
        value = os.getenv(name, '').strip()
        if value and not outside_common_webroots(ROOT / value):
            raise RuntimeError(f'{name} points into a common web document root; update the local .env.')


class InputError(ValueError):
    pass


class CredentialError(Exception):
    pass


def unique_json_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError('Duplicate JSON member.')
        data[key] = value
    return data


def make_request(data):
    if not isinstance(data, dict) or set(data) - {'provider', 'source', 'target', 'amount', 'date'}:
        raise InputError('Invalid query fields.')
    provider = data.get('provider')
    source, target, amount, day = (data.get(k) for k in ('source', 'target', 'amount', 'date'))
    if provider not in ('visa', 'mastercard'):
        raise InputError('Choose Visa or Mastercard.')
    if source not in CURRENCIES or target not in CURRENCIES or source == target:
        raise InputError('Choose two different supported currencies.')
    if not isinstance(amount, str) or not AMOUNT.fullmatch(amount) or not Decimal('0.01') <= Decimal(amount) <= Decimal('100000'):
        raise InputError('Amount must be 0.01 to 100000, with up to two decimal places.')
    if provider == 'visa':
        if day not in (None, ''):
            raise InputError('Visa historical queries are not supported.')
        day = None
    else:
        if not isinstance(day, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
            raise InputError('Mastercard requires an explicit YYYY-MM-DD date.')
        try:
            if date.fromisoformat(day) > datetime.now(MYT).date():
                raise InputError('Choose a date no later than today.')
        except ValueError:
            raise InputError('Choose a valid, non-future date.') from None
    return provider, FxRequest(source, target, Decimal(amount), day)


def provider_credentials(provider):
    try:
        assert_safe_location()
        values = credentials.visa_credentials() if provider == 'visa' else credentials.mastercard_credentials()
        paths = values[:2] if provider == 'visa' else values[:1]
        if not all(outside_common_webroots(p) for p in paths):
            raise RuntimeError('Unsafe credential file location.')
        return values
    except (FxError, RuntimeError):
        raise CredentialError('Check local Sandbox configuration, credential files and their location.') from None


def status():
    output = {}
    for provider in ('visa', 'mastercard'):
        try:
            provider_credentials(provider)
            output[provider] = 'CONFIGURED'
        except Exception:
            output[provider] = 'NOT READY'
    return {'providers': output, 'currencies': CURRENCIES, 'notice': 'Configuration check only; no API request made.'}


def query(data):
    provider, req = make_request(data)
    values = provider_credentials(provider)
    if provider == 'visa':
        quote = visa.visa_quote(req, *values)
    else:
        try:
            key = mastercard.load_mastercard_signing_key(values[0], values[2])
        except FxError:
            raise CredentialError('Mastercard keystore could not be opened. Check local password and file.') from None
        quote = mastercard.mastercard_quote(req, *values, signing_key=key)
    validate_quote(quote, req, require_date=(provider == 'mastercard'))
    return quote.summary()


def validation(data):
    if not isinstance(data, dict) or set(data) != {'mode'} or data['mode'] not in ('offline', 'sandbox', 'history'):
        raise InputError('Choose offline, sandbox or history validation.')
    mode = data['mode']
    rows = check_offline()
    expected = 8 if mode == 'offline' else (15 if mode == 'history' else 14)
    if mode != 'offline' and len(rows) == 8 and all(r.status == 'PASS' for r in rows):
        # Check both configurations and all credential paths before batch networking.
        provider_credentials('visa')
        provider_credentials('mastercard')
        rows += check_live(mode == 'history')
    counts = {key: sum(r.status == key for r in rows) for key in ('PASS','FAIL','BLOCKED','SKIP')}
    # Only output known case names and status, not arbitrary diagnostic text.
    details = {'PASS':'Validated', 'FAIL':'Check failed; use local CLI for diagnostic details.',
               'BLOCKED':'Provider rejected request or date.', 'SKIP':'Not executed.'}
    return {'checks':[{'name':r.name,'status':r.status,'detail':details.get(r.status,'Unknown status')} for r in rows],
            'counts':counts, 'expected':expected, 'complete_pass':len(rows) == expected and counts['PASS'] == expected}


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address=(HOST, PORT), *, history_path=ROOT / '.fx-data' / 'provider-history.sqlite3'):
        if address[0] != HOST:
            raise ValueError('Loopback IPv4 only.')
        super().__init__(address, Handler)
        self.token = secrets.token_hex(32)
        self.operation_lock = threading.Lock()
        self.gateway = Gateway()
        self.auto_engine = Engine(gateway=self.gateway)
        self.history = History(history_path)
        self.authority = f'{HOST}:{self.server_port}'
        self.origin = f'http://{self.authority}'


class Handler(BaseHTTPRequestHandler):
    server_version = 'MYFXLocal/0.9'
    sys_version = ''
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def log_message(self, fmt, *args):
        # No request headers, URLs, payloads or provider credentials in logs.
        pass

    def reply(self, code, data, mime='application/json; charset=utf-8', *, comparison=False):
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8') if mime.startswith('application/json') else data
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        policy = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        if comparison:
            policy = policy.replace("connect-src 'self'", "connect-src 'self' https://api.frankfurter.dev") + "; img-src 'self'; style-src-attr 'unsafe-inline'"
        self.send_header('Content-Security-Policy', policy)
        self.end_headers()
        self.wfile.write(raw)

    def error(self, code, category, message):
        self.reply(code, {'ok':False,'category':category,'message':message,'environment':'sandbox','publishable':False})

    def discard_rejected_body(self):
        # Finish the response before discarding bounded bytes on this closing connection.
        # Closing with unread request bytes can reset the connection on Windows.
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,5}', lengths[0]):
            return
        size = int(lengths[0])
        try:
            self.connection.shutdown(socket.SHUT_WR)
            deadline = monotonic() + 0.25
            remaining = min(size, MAX_BODY)
            while remaining:
                wait = deadline - monotonic()
                if wait <= 0:
                    break
                self.connection.settimeout(wait)
                chunk = self.rfile.read1(remaining)
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            pass

    def allowed(self):
        if self.client_address[0] != HOST or self.headers.get_all('Host') != [self.server.authority]:
            self.error(403,'SECURITY','Local origin only.')
            return False
        return True

    def do_GET(self):
        if not self.allowed(): return
        # Explicit allowlist only: no generic repository file serving.
        routes = {
            '/': (ROOT / 'index.html', 'text/html; charset=utf-8'),
            '/index.html': (ROOT / 'index.html', 'text/html; charset=utf-8'),
            '/app.js': (ROOT / 'app.js', 'text/javascript; charset=utf-8'),
            '/style.css': (ROOT / 'style.css', 'text/css; charset=utf-8'),
            '/favicon.svg': (ROOT / 'favicon.svg', 'image/svg+xml'),
            '/docs/data-sources.md': (ROOT / 'docs/data-sources.md', 'text/plain; charset=utf-8'),
            '/api-management': (ASSETS / 'dashboard.html', 'text/html; charset=utf-8'),
            '/assets/dashboard.css': (ASSETS / 'dashboard.css', 'text/css; charset=utf-8'),
            '/assets/dashboard.js': (ASSETS / 'dashboard.js', 'text/javascript; charset=utf-8'),
            '/assets/auto-quotes.js': (ASSETS / 'auto-quotes.js', 'text/javascript; charset=utf-8'),
            '/assets/provider-history.js': (ASSETS / 'provider-history.js', 'text/javascript; charset=utf-8'),
            '/assets/compare-local.js': (ASSETS / 'compare-local.js', 'text/javascript; charset=utf-8'),
            '/assets/compare-local.css': (ASSETS / 'compare-local.css', 'text/css; charset=utf-8'),
        }
        if self.path not in routes:
            self.error(404,'NOT_FOUND','Route not available.')
            return
        path, mime = routes[self.path]
        # A symlink or junction must not turn an allowed asset into a secret.
        if not path.is_file() or path.resolve() != path.absolute():
            self.error(404,'NOT_FOUND','Route not available.')
            return
        raw = path.read_bytes()
        comparison = self.path in ('/', '/index.html')
        if comparison:
            panel_path = ASSETS / 'compare-panel.html'
            if not panel_path.is_file() or panel_path.resolve() != panel_path.absolute():
                self.error(500,'INTERNAL','Local integration panel unavailable.')
                return
            panel = panel_path.read_bytes()
            if any(raw.count(marker) != 1 for marker in (b'</head>', b'</body>', b'<section class="panel"><div class="top"><div><span class="eyebrow">03 / HISTORY')):
                self.error(500,'INTERNAL','Original comparison template does not match integration markers.')
                return
            raw = raw.replace(b'</head>', b'<meta name="dashboard-token" content="__DASHBOARD_TOKEN__"><link rel="stylesheet" href="/assets/compare-local.css"></head>', 1)
            raw = raw.replace(b'<section class="panel"><div class="top"><div><span class="eyebrow">03 / HISTORY', panel + b'<section class="panel"><div class="top"><div><span class="eyebrow">03 / HISTORY', 1)
            raw = raw.replace(b'</body>', b'<script type="module" src="/assets/compare-local.js"></script><script type="module" src="/assets/auto-quotes.js"></script><script type="module" src="/assets/provider-history.js"></script></body>', 1)
        if comparison or self.path == '/api-management':
            raw = raw.replace(b'__DASHBOARD_TOKEN__', self.server.token.encode('ascii'))
        self.reply(200, raw, mime, comparison=comparison)

    def do_POST(self):
        if not self.allowed():
            self.discard_rejected_body()
            return
        tokens = self.headers.get_all('X-Dashboard-Token', [])
        if (self.headers.get_all('Origin') != [self.server.origin] or len(tokens) != 1
                or not hmac.compare_digest(tokens[0].encode('utf-8'), self.server.token.encode('ascii'))):
            self.error(403,'SECURITY','Invalid origin or session token.')
            self.discard_rejected_body()
            return
        history_routes = ('/api/provider-history', '/api/provider-history/save')
        if self.path not in ('/api/status','/api/query','/api/validate','/api/auto-quotes','/api/wise-validation','/api/provider-registry','/api/provider-settings', *history_routes):
            self.error(404,'NOT_FOUND','Route not available.')
            self.discard_rejected_body()
            return
        if (self.headers.get_all('Transfer-Encoding') is not None
                or len(self.headers.get_all('Content-Type', [])) != 1
                or self.headers.get_content_type() != 'application/json'):
            self.error(415,'INPUT','JSON requests only.')
            self.discard_rejected_body()
            return
        try:
            lengths = self.headers.get_all('Content-Length')
            if not lengths or len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,5}', lengths[0]): raise ValueError()
            size = int(lengths[0])
            if not 0 < size <= MAX_BODY:
                self.error(413,'INPUT','Request too large or empty.')
                self.discard_rejected_body()
                return
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError()
            data = json.loads(body, object_pairs_hook=unique_json_object)
            if not isinstance(data,dict): raise ValueError()
        except (ValueError, UnicodeError, TimeoutError, RecursionError):
            self.error(400,'INPUT','Invalid JSON request.'); return
        if self.path in history_routes:
            try:
                result = self.server.history.run(data, save=self.path.endswith('/save'))
                self.reply(200, {'ok': True, 'environment': 'local_history', 'publishable': False, 'result': result})
            except HistoryInput as exc:
                self.error(400, 'INPUT', str(exc))
            except Exception:
                self.error(500, 'INTERNAL', 'Local provider history is unavailable.')
            return
        if not self.server.operation_lock.acquire(blocking=False):
            self.error(409,'BUSY','Another dashboard operation is running.'); return
        try:
            if self.path == '/api/status':
                if data: raise InputError('Unexpected status fields.')
                result = status()
            elif self.path == '/api/provider-registry':
                if data: raise InputError('Unexpected registry fields.')
                result = self.server.gateway.snapshot()
            elif self.path == '/api/provider-settings':
                result = self.server.gateway.configure(data)
                self.server.auto_engine.cache.clear()
            elif self.path == '/api/query':
                # Invalid inputs remain subject to the original query validator.
                provider = data.get('provider')
                if isinstance(provider,str) and provider in ('visa','mastercard'):
                    make_request(data)
                    assert_safe_location()
                    self.server.gateway.reserve({provider:1})
                result = query(data)
            elif self.path == '/api/auto-quotes': result = self.server.auto_engine.run(data, query, assert_safe_location)
            elif self.path == '/api/wise-validation':
                if set(data) != {'confirm'} or data['confirm'] is not True:
                    raise InputError('Explicit confirmation required.')
                assert_safe_location()
                from wise_sandbox_validation import run, MAX_QUERIES
                self.server.gateway.reserve({'wise':MAX_QUERIES})
                rows = run()
                result = {'checks':[{'name':label,'status':state} for state,label,_ in rows], 'complete_pass':len(rows)==7 and all(r[0]=='PASS' for r in rows)}
            else:
                if set(data)=={'mode'} and data['mode'] in ('sandbox','history'):
                    assert_safe_location()
                    self.server.gateway.reserve({'visa':3,'mastercard':4 if data['mode']=='history' else 3})
                result = validation(data)
            self.reply(200, {'ok':True,'environment':'sandbox','publishable':False,'result':result})
        except (InputError, AutoInput, RegistryInput) as exc: self.error(400,'INPUT',str(exc))
        except BudgetDenied as exc: self.error(429,'RATE_LIMIT',str(exc))
        except PolicyDenied as exc: self.error(403,'POLICY',str(exc))
        except CredentialError as exc: self.error(422,'CREDENTIAL',str(exc))
        except FxBusinessError: self.error(422,'PROVIDER','Sandbox provider rejected the request or selected date.')
        except FxTransportError: self.error(502,'NETWORK','Sandbox connection, TLS or HTTP request failed. Check local CLI.')
        except FxSchemaError: self.error(502,'VALIDATION','Provider response failed validation.')
        except FxError: self.error(422,'API','Sandbox request could not be completed. Check local CLI.')
        except Exception: self.error(500,'INTERNAL','Unexpected local error. Details suppressed.')
        finally: self.server.operation_lock.release()

    def do_OPTIONS(self):
        self.error(405,'SECURITY','Cross-origin requests are not supported.')


def main():
    try:
        assert_safe_location()
    except (RuntimeError, FxError) as exc:
        print('Dashboard startup blocked:', exc)
        return 1
    try:
        with DashboardServer() as server:
            print('MY FX Compare | Local Dashboard | Provider API requests are Sandbox-only')
            print('Open http://127.0.0.1:5050/ in your local browser. Ctrl+C to stop.')
            try: server.serve_forever()
            except KeyboardInterrupt: pass
    except OSError:
        print('Unable to bind localhost port 5050. Check whether it is already in use.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
