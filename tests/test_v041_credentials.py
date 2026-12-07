"""Local-only regression tests for env loading; no real credentials or API calls."""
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
