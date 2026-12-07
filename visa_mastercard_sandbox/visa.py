"""Visa FX v2 Sandbox adapter. Basic Auth + mutual TLS. Never emits credentials."""
from pathlib import Path
import requests
from .models import FxRequest, FxQuote, FxError, FxTransportError, FxBusinessError, FxSchemaError, money

VISA_URL = "https://sandbox.api.visa.com/forexrates/v2/foreignexchangerates"
# Small, explicitly tested ISO 4217 numeric mapping. Extend deliberately, never guess codes.
NUMERIC_CODES = {
    "MYR": "458", "JPY": "392", "USD": "840", "SGD": "702",
    "EUR": "978", "GBP": "826", "THB": "764", "CNY": "156",
    "AUD": "036", "KRW": "410", "HKD": "344", "IDR": "360",
}


def parse_visa(data: object, request: FxRequest) -> FxQuote:
    if not isinstance(data, dict):
        raise FxSchemaError("Visa: response is not an object")
    # Do not treat a successful HTTP response as a successful FX quote.
    if data.get("errorCode") or data.get("error") or data.get("responseStatus") == "ERROR":
        raise FxBusinessError("Visa: business-level error in response")
    if data.get("rateProductCode") not in (None, "A"):
        raise FxSchemaError("Visa: unexpected rate product")
    rate = money(data.get("conversionRate"), "Visa conversionRate")
    converted = money(data.get("destinationAmount"), "Visa destinationAmount")
    # Visa sourceAmount is interpreted as major units in the user's verified Sandbox response.
    # API conversion rate may be rounded differently from integer-currency settlement amount.
    return FxQuote(
        provider="visa", environment="sandbox", product="Visa FX V2 rateProductCode A / PUSH",
        source=request.source, target=request.target, source_amount=request.amount,
        target_amount=converted, rate=rate, rate_date=None,
        requested_date=request.requested_date,
        fee_note="No card issuer markup confirmed; FX API PUSH context is NOT a retail card quote",
    )


def visa_quote(request: FxRequest, cert: Path, key: Path, username: str, password: str,
               timeout: int = 30, session=None) -> FxQuote:
    if request.source not in NUMERIC_CODES or request.target not in NUMERIC_CODES:
        raise FxError("Visa currency not configured; add verified ISO numeric code first")
    if request.requested_date:
        raise FxError("Historical date is not enabled for this Visa v2 request; do not silently use today's rate")
    if not cert.is_file() or not key.is_file():
        raise FxError("Visa client certificate/private key not found")
    if not username or not password:
        raise FxError("Visa Username and Password required")
    payload = {
        "rateProductCode": "A", "sourceCurrencyCode": NUMERIC_CODES[request.source],
        "destinationCurrencyCode": NUMERIC_CODES[request.target],
        "sourceAmount": str(request.amount), "transactionType": "PUSH",
    }
    client = session if session is not None else requests
    try:
        response = client.post(VISA_URL, auth=(username, password),
                               cert=(str(cert), str(key)), json=payload,
                               timeout=timeout, allow_redirects=False)
    except requests.RequestException:
        raise FxTransportError("Visa: network, TLS or request failure; details suppressed") from None
    if response.status_code != 200:
        raise FxTransportError(f"Visa: HTTP {response.status_code} (details suppressed)")
    try:
        result = response.json()
    except ValueError:
        raise FxSchemaError("Visa: expected JSON response") from None
    return parse_visa(result, request)
