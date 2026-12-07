"""Mastercard Enhanced sandbox OAuth 1.0a RSA-SHA256 adapter."""
from pathlib import Path
import requests
from .models import FxRequest, FxQuote, FxError, FxTransportError, FxBusinessError, FxSchemaError, money

MC_BASE = "https://sandbox.api.mastercard.com/enhanced/settlement/currencyrate"


def parse_mastercard(data: object, req: FxRequest) -> FxQuote:
    if not isinstance(data, dict):
        raise FxSchemaError("Mastercard: response is not an object")
    outer = data.get("data")
    if not isinstance(outer, dict):
        raise FxSchemaError("Mastercard: missing data object")
    if outer.get("errorCode") is not None or data.get("errorCode") is not None:
        raise FxBusinessError("Mastercard: API returned business error (check date entitlement)")
    mc = outer.get("mastercard")
    if not isinstance(mc, dict):
        raise FxSchemaError("Mastercard: missing mastercard result")
    if mc.get("reasonCode") not in (None, ""):
        raise FxBusinessError("Mastercard: rate unavailable or rejected")
    rate = money(mc.get("mastercardConvRateExclAllFees"), "mastercardConvRateExclAllFees")
    billed = money(mc.get("crdhldBillAmtExclAllFees"), "crdhldBillAmtExclAllFees")
    rate_date = mc.get("mastercardFxRateDate") or outer.get("rateDate")
    if not isinstance(rate_date, str) or not rate_date:
        raise FxSchemaError("Mastercard: rate date missing")
    if req.requested_date and rate_date != req.requested_date:
        raise FxBusinessError("Mastercard: effective rate date differs from requested date")
    return FxQuote(
        provider="mastercard", environment="sandbox", product="Mastercard Enhanced summary-rates",
        source=req.source, target=req.target, source_amount=req.amount, target_amount=billed,
        rate=rate, rate_date=rate_date, requested_date=req.requested_date,
        fee_note="Excludes all fees; zero bank percentage/fixed fee requested; not an issuer statement",
    )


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
    if not req.requested_date:
        raise FxError("Mastercard Enhanced query needs explicit date")
    if not p12.is_file():
        raise FxError("Mastercard signing .p12 file not found")
    if not consumer_key or not key_password:
        raise FxError("Mastercard consumer key and keystore password required")
    # Caller may reuse the same signing key across bounded API calls.
    from oauth1.oauth import OAuth
    if signing_key is None:
        signing_key = load_mastercard_signing_key(p12, key_password)
    params = {
        "rate_date": req.requested_date,
        "trans_curr": req.source,
        "trans_amt": str(req.amount),
        "crdhld_bill_curr": req.target,
        "bank_fee_pct": "0",
        "bank_fee_fixed": "0",
    }
    prepared = requests.Request("GET", MC_BASE + "/subscribed/summary-rates", params=params,
                                headers={"Accept": "application/json"}).prepare()
    try:
        auth = OAuth.get_authorization_header(prepared.url, "GET", None, consumer_key, signing_key)
    except Exception:
        raise FxError("Mastercard OAuth signing failed") from None
    prepared.headers["Authorization"] = auth
    try:
        if session is not None:
            response = session.send(prepared, timeout=timeout, allow_redirects=False)
        else:
            with requests.Session() as client:
                response = client.send(prepared, timeout=timeout, allow_redirects=False)
    except requests.RequestException:
        raise FxTransportError("Mastercard: network or request failure; details suppressed") from None
    if response.status_code != 200:
        raise FxTransportError(f"Mastercard: HTTP {response.status_code} (details suppressed)")
    try:
        body = response.json()
    except ValueError:
        raise FxSchemaError("Mastercard: expected JSON response") from None
    return parse_mastercard(body, req)
