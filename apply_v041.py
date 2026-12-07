"""Apply a narrowly scoped MY FX Compare v0.4.1 upgrade to the checked-out repo.

No credentials are read by this installer. Backups live in a Git-ignored directory.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / '.v041-backup'
EXPECTED = {
    'sandbox_fx_validation.py': 'f72086ed6401a77a90e46f2f9a4019bf0f9f38ea',
    'sandbox_fx_test.py': '6200dcfcac5fc1ef4639c3f7c017494e60c21e81',
    'visa_mastercard_sandbox/mastercard.py': 'aaf333ccd87d617f8f43e3653ddcc5bbb8450fe4',
    'visa_sandbox_test.py': '9f27d46f6332406d765d6267892db31cae540b74',
    'mastercard_sandbox_test.py': '9af8044ce0ca9fb3c5df17a1edfde7615058519c',
    'mastercard_enhanced_test.py': '5f5ee2ea43f5941d9b8ed992fe2f963169a3cd69',
    'requirements.txt': 'a81c7b8d0fffb8635d93d2b355ad4733ca9167a2',
    '.gitignore': '742afb626ac254a1baec6a50d28935f947661806',
    '.github/workflows/check.yml': '8290483616b1d7bf1286c51bf6ea32fa35edcf8c',
    'README.md': 'edea85fcefc17a67446fcb15e96a24771a4b5b0e',
}

def git_blob_sha(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def replace_once(s, old, new, path):
    if s.count(old) != 1:
        raise RuntimeError(f'{path}: expected exactly one match for {old[:60]!r}; found {s.count(old)}')
    return s.replace(old, new)

CREDENTIALS = '''"""Local Sandbox-only environment and credential resolution.

Secrets are never logged, saved, or sent to GitHub Pages.
"""
import os
from pathlib import Path
from dotenv import load_dotenv
from .models import FxError

ROOT = Path(__file__).resolve().parent.parent


def load_local_env():
    # OS environment takes precedence if an explicit value already exists.
    load_dotenv(ROOT / ".env", override=False)
    if os.getenv("FX_API_ENVIRONMENT", "sandbox").lower() != "sandbox":
        raise FxError("Only FX_API_ENVIRONMENT=sandbox is permitted")
    if os.getenv("FX_ALLOW_PRODUCTION", "false").lower() not in ("false", "0", "no", "off"):
        raise FxError("FX_ALLOW_PRODUCTION must be false")


def required_env(name):
    load_local_env()
    value = os.getenv(name, "").strip()
    if not value:
        raise FxError(f"Missing {name} in local .env or process environment")
    return value


def resolve_file(name, default, *, optional_glob=None):
    load_local_env()
    value = os.getenv(name, "").strip()
    # .env.example uses xxxx as a placeholder; discover a unique local key instead.
    if value and "xxxx" not in value.lower():
        p = Path(value)
        p = p if p.is_absolute() else ROOT / p
    elif optional_glob:
        found = sorted((ROOT / ".secrets" / "visa").glob(optional_glob))
        if len(found) != 1:
            raise FxError(f"Expected exactly one local file for {name}")
        p = found[0]
    else:
        p = ROOT / default
    if not p.is_file():
        raise FxError(f"Local credential file missing: {name}")
    return p


def visa_credentials():
    cert = resolve_file("VISA_CERT_PATH", ".secrets/visa/cert.pem")
    key = resolve_file("VISA_KEY_PATH", ".secrets/visa/privateKey-xxxx.pem", optional_glob="privateKey-*.pem")
    return (cert, key, required_env("VISA_SANDBOX_USERNAME"), required_env("VISA_SANDBOX_PASSWORD"))


def mastercard_credentials():
    keyfile = resolve_file("MASTERCARD_KEYSTORE_PATH", ".secrets/mastercard/sbx_signing.p12")
    return (keyfile, required_env("MASTERCARD_CONSUMER_KEY"), required_env("MASTERCARD_KEYSTORE_PASSWORD"))
'''

TESTS = '''"""Local-only regression tests for env loading; no real credentials or API calls."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from visa_mastercard_sandbox.models import FxError
from visa_mastercard_sandbox import credentials

class LocalCredentialTests(unittest.TestCase):
    def test_missing_value_fails_closed(self):
        with patch.object(credentials, 'load_local_env'), patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(FxError, 'Missing VISA_SANDBOX_USERNAME'):
                credentials.required_env('VISA_SANDBOX_USERNAME')

    def test_env_value_reused_without_prompt(self):
        with patch.object(credentials, 'load_local_env'), patch.dict(os.environ, {'MASTERCARD_CONSUMER_KEY': 'test-only'}, clear=True):
            self.assertEqual(credentials.required_env('MASTERCARD_CONSUMER_KEY'), 'test-only')

    def test_production_flag_rejected(self):
        with patch.dict(os.environ, {'FX_API_ENVIRONMENT':'production', 'FX_ALLOW_PRODUCTION':'false'}, clear=True):
            with self.assertRaises(FxError):
                credentials.load_local_env()
        with patch.dict(os.environ, {'FX_API_ENVIRONMENT':'sandbox', 'FX_ALLOW_PRODUCTION':'true'}, clear=True):
            with self.assertRaises(FxError):
                credentials.load_local_env()

    def test_unique_key_autodiscovery_and_ambiguous_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keys = root / '.secrets' / 'visa'
            keys.mkdir(parents=True)
            (keys/'privateKey-one.pem').write_text('fake', encoding='utf-8')
            with patch.object(credentials, 'ROOT', root), patch.object(credentials, 'load_local_env'), patch.dict(os.environ, {}, clear=True):
                self.assertEqual(credentials.resolve_file('VISA_KEY_PATH', '', optional_glob='privateKey-*.pem').name, 'privateKey-one.pem')
                (keys/'privateKey-two.pem').write_text('fake', encoding='utf-8')
                with self.assertRaises(FxError):
                    credentials.resolve_file('VISA_KEY_PATH', '', optional_glob='privateKey-*.pem')

if __name__ == '__main__':
    unittest.main()
'''


def apply_changes(sources):
    modified = {}
    path = 'sandbox_fx_validation.py'
    s = sources[path]
    s = replace_once(s, 'import json\nimport os\nfrom dataclasses import asdict, dataclass\nfrom datetime import datetime\n', '', path)
    s = replace_once(s, 'from getpass import getpass\nfrom pathlib import Path\n', '', path)
    s = replace_once(s, 'from dotenv import load_dotenv\n\n', '', path)
    s = replace_once(s, 'from visa_mastercard_sandbox.mastercard import parse_mastercard\n', 'from visa_mastercard_sandbox.mastercard import parse_mastercard, load_mastercard_signing_key\nfrom visa_mastercard_sandbox.credentials import visa_credentials, mastercard_credentials\n', path)
    s = replace_once(s, '''BASE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parent

load_dotenv(BASE / ".env")

visa_username = os.getenv("VISA_SANDBOX_USERNAME")
visa_password = os.getenv("VISA_SANDBOX_PASSWORD")

mastercard_consumer_key = os.getenv("MASTERCARD_CONSUMER_KEY")
mastercard_password = os.getenv("MASTERCARD_KEYSTORE_PASSWORD")

''', '', path)
    start = s.index('def load_credentials():')
    end = s.index('\ndef check_live(', start)
    s = s[:start] + '''def load_credentials():
    """Use local .env; never prompt or print secrets."""
    return visa_credentials(), mastercard_credentials()

''' + s[end:]
    s = replace_once(s, '''    creds = load_credentials()
    cert,key,user,password,p12,consumer,keystore_password = creds
    results = []
''', '''    results = []
''', path)
    s = replace_once(s, '''    for source,target,amount in VISA_CASES:
''', '''    try:
        cert,key,user,password = visa_credentials()
    except FxError as exc:
        results.append(Check('visa_credentials', 'FAIL', str(exc)))
        cert = None
    for source,target,amount in (VISA_CASES if cert is not None else ()):
''', path)
    s = replace_once(s, '''    cases=MC_CASES+(MC_HISTORY if include_history else ())
    for source,target,amount,day in cases:
''', '''    cases=MC_CASES+(MC_HISTORY if include_history else ())
    try:
        p12,consumer,keystore_password = mastercard_credentials()
        signing_key = load_mastercard_signing_key(p12, keystore_password)
    except FxError as exc:
        results.append(Check('mastercard_credentials', 'FAIL', str(exc)))
        results.extend(Check(f'mastercard_{a}_{b}_{v}_{d}', 'SKIP', 'Keystore initialization failed') for a,b,v,d in cases)
        return results
    for source,target,amount,day in cases:
''', path)
    s = replace_once(s, 'mastercard_quote(req,p12,consumer,keystore_password)', 'mastercard_quote(req,p12,consumer,keystore_password,signing_key=signing_key)', path)
    s = replace_once(s, "help='Enable bounded API calls to the Sandbox; prompts locally for secrets'", "help='Enable bounded Sandbox API calls using local .env (no prompts)'", path)
    modified[path] = s

    path = 'sandbox_fx_test.py'
    s = sources[path]
    s = replace_once(s, 'from getpass import getpass\nfrom pathlib import Path\n', '', path)
    s = replace_once(s, "from visa_mastercard_sandbox.models import FxRequest, FxError\n", "from visa_mastercard_sandbox.models import FxRequest, FxError\nfrom visa_mastercard_sandbox.credentials import visa_credentials, mastercard_credentials\n", path)
    s = replace_once(s, "ROOT = Path(__file__).resolve().parent\nSECRETS = ROOT / '.secrets'\n", '', path)
    a = s.index("            visa_dir = SECRETS / 'visa'")
    b = s.index("        else:\n", a)
    s = s[:a] + '''            cert, key, username, password = visa_credentials()
            quote = visa_quote(req, cert, key, username, password)
''' + s[b:]
    a = s.index("            quote = mastercard_quote(req, SECRETS")
    b = s.index("        print('Status: VALID SANDBOX RESPONSE')", a)
    s = s[:a] + '''            p12, consumer_key, password = mastercard_credentials()
            quote = mastercard_quote(req, p12, consumer_key, password)
''' + s[b:]
    modified[path] = s

    path='visa_mastercard_sandbox/mastercard.py'
    s=sources[path]
    s=replace_once(s, '\ndef mastercard_quote(req: FxRequest, p12: Path, consumer_key: str, key_password: str,\n                     timeout: int = 30, session=None) -> FxQuote:\n', '''
def load_mastercard_signing_key(p12: Path, password: str):
    """Open the .p12 once per validation run, before any API requests."""
    if not p12.is_file():
        raise FxError("Mastercard signing .p12 file not found")
    if not password:
        raise FxError("Mastercard keystore password required")
    import oauth1.authenticationutils as authenticationutils
    try:
        return authenticationutils.load_signing_key(str(p12), password)
    except Exception:
        raise FxError("Mastercard keystore could not be opened; check local path/password") from None


def mastercard_quote(req: FxRequest, p12: Path, consumer_key: str, key_password: str,
                     timeout: int = 30, session=None, signing_key=None) -> FxQuote:
''', path)
    s=replace_once(s, '''    # Load official package lazily so parsing/tests run without private keys.
    from oauth1.oauth import OAuth
    import oauth1.authenticationutils as authenticationutils
    try:
        signing_key = authenticationutils.load_signing_key(str(p12), key_password)
    except Exception:
        raise FxError("Mastercard keystore could not be opened") from None
''', '''    # Caller may reuse the same signing key across bounded API calls.
    from oauth1.oauth import OAuth
    if signing_key is None:
        signing_key = load_mastercard_signing_key(p12, key_password)
''', path)
    modified[path]=s

    # Retain legacy standalone diagnostics but fix their broken import and .env loading.
    for path in ('visa_sandbox_test.py', 'mastercard_sandbox_test.py', 'mastercard_enhanced_test.py'):
        s=sources[path]
        s=replace_once(s, 'from pathlib import Path\n', 'import os\nfrom pathlib import Path\nfrom visa_mastercard_sandbox.credentials import load_local_env\n\nload_local_env()\n', path)
        modified[path]=s
    path='mastercard_sandbox_test.py'
    s=modified[path]
    s=replace_once(s, '''    if rate_data is not None:
        data = rate_data.get("data", {})

    if not isinstance(data, dict):
''', '''    data = rate_data.get("data", {}) if isinstance(rate_data, dict) else None

    if not isinstance(data, dict):
''', path)
    modified[path]=s

    path='requirements.txt'
    modified[path]=sources[path].rstrip()+'\npython-dotenv>=1.0,<2\n'
    path='.gitignore'
    modified[path]=sources[path].rstrip()+'\n.v041-backup/\n'
    path='.github/workflows/check.yml'
    modified[path]=sources[path].rstrip()+'''\n      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: python -m pip install -r requirements.txt
      - run: python -m unittest discover -s tests -v
'''
    modified['README.md']=sources['README.md'].rstrip()+'''

## V0.4.1 — Local Sandbox credentials

Install local Python dependencies with `python -m pip install -r requirements.txt`.
Copy `.env.example` to `.env` locally, fill Visa and Mastercard credentials, and
keep `.env` and `.secrets/` out of Git. Existing process environment variables
take precedence over `.env`.

The bounded Sandbox check is `python sandbox_fx_validation.py --live` (add
`--history` for the experimental historical case); the single-provider test is
`python sandbox_fx_test.py --provider mastercard --from-currency JPY --to-currency MYR --amount 1000 --date 2026-12-04`.
No interactive prompts are needed. A missing or invalid credential fails closed,
and the Mastercard signing key is loaded only once for a validation matrix.
All responses remain TEST DATA and are never exposed in the published site.
'''
    modified['visa_mastercard_sandbox/credentials.py']=CREDENTIALS
    modified['tests/test_v041_credentials.py']=TESTS
    return modified


def main():
    if not (ROOT/'visa_mastercard_sandbox'/'models.py').is_file():
        raise RuntimeError('Run this installer in the my-fx-compare project root')
    for p in ('visa_mastercard_sandbox/credentials.py', 'tests/test_v041_credentials.py'):
        if (ROOT/p).exists():
            raise RuntimeError(f'New target already exists: {p}; aborting to avoid overwrite')
    sources={}
    for p,expected in EXPECTED.items():
        raw=(ROOT/p).read_bytes()
        actual=git_blob_sha(raw)
        if actual!=expected:
            raise RuntimeError(f'{p}: differs from reviewed GitHub version; aborting (expected {expected}, got {actual})')
        sources[p]=raw.decode('utf-8')
    changes=apply_changes(sources)  # preflight all replacements before writing
    BACKUP.mkdir(exist_ok=True)
    for p in EXPECTED:
        dest=BACKUP/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((ROOT/p).read_bytes())
    for p,content in changes.items():
        dest=ROOT/p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content,encoding='utf-8',newline='\n')
    print(f'Applied {len(changes)} files. Original tracked files backed up at {BACKUP.name}/')
    print('No .env file or secret was created or read by this installer.')
    print('Next: python -m pip install -r requirements.txt')
    print('Then: python -m unittest discover -s tests -v')
    print('Then: python sandbox_fx_validation.py --live')

if __name__=='__main__':
    try:
        main()
    except Exception as e:
        print('Upgrade aborted:',e,file=sys.stderr)
        sys.exit(1)
