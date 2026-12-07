"""Local Sandbox-only environment and credential resolution.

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
