
from pathlib import Path
from getpass import getpass
from datetime import datetime
from zoneinfo import ZoneInfo
import requests

import oauth1.authenticationutils as authenticationutils
from oauth1.oauth import OAuth

# ==========================================
# 1. Mastercard Sandbox Configuration
# ==========================================

BASE = Path(__file__).resolve().parent
KEY_FILE = (
    BASE / ".secrets" / "mastercard" / "sbx_signing.p12"
)

API_BASE = (
    "https://sandbox.api.mastercard.com"
    "/settlement/currencyrate"
)

if not KEY_FILE.is_file():
    raise SystemExit("Mastercard signing key not found.")

print("Mastercard Signing Key: FOUND")

consumer_key = input("Mastercard Consumer Key: ").strip()
key_password = getpass("Mastercard Keystore Password: ")

if not consumer_key or not key_password:
    raise SystemExit("Credentials cannot be empty.")

try:
    signing_key = authenticationutils.load_signing_key(
        str(KEY_FILE),
        key_password
    )
    print("Mastercard Signing Key: LOADED")
except Exception:
    raise SystemExit(
        "Unable to load signing key. "
        "Check keystore password."
    )

# ==========================================
# 2. Authenticated GET helper
# ==========================================

def mastercard_get(path, params=None):
    url = API_BASE + path

    # Prepare the full URL with query parameters
    request = requests.Request(
        "GET",
        url,
        params=params,
        headers={"Accept": "application/json"}
    )

    prepared = request.prepare()

    # The OAuth signature must cover the final URL
    authorization = OAuth.get_authorization_header(
        prepared.url,
        "GET",
        None,
        consumer_key,
        signing_key
    )

    prepared.headers["Authorization"] = authorization

    with requests.Session() as session:
        response = session.send(
            prepared,
            timeout=30,
            allow_redirects=False
        )

    print("HTTP Status:", response.status_code)

    # Do not print Authorization headers or credentials
    if 300 <= response.status_code < 400:
        print("Redirect returned. Request not followed.")
        return None

    if not response.ok:
        print("API request unsuccessful.")
        return None

    try:
        return response.json()
    except ValueError:
        print("Unexpected non-JSON response.")
        return None


# ==========================================
# 3. Test Supported Currencies
# ==========================================

print("\n=== TEST 1: Supported Currencies ===")

try:
    currency_data = mastercard_get(
        "/settlement-currencies"
    )

    if currency_data is not None:
        data = currency_data.get("data", {})
        currencies = data.get("currencies", [])

        print("API Request: SUCCESS")

        if isinstance(currencies, list):
            print("Currency Count:", len(currencies))

except requests.RequestException as exc:
    print("Network error:", type(exc).__name__)


# ==========================================
# 4. Test JPY to MYR Card Spending
# ==========================================

print("\n=== TEST 2: JPY to MYR ===")

# Transaction currency: JPY
# Card billing currency: MYR
#
# Example:
# Spend 1000 JPY using a MYR-billed card.

test_date = input(
    "FX Date (YYYY-MM-DD, default 2023-02-27): "
).strip() or "2023-02-27"

try:
    datetime.strptime(test_date, "%Y-%m-%d")
except ValueError:
    raise SystemExit("Invalid FX date.")

params = {
    "fxDate": test_date,
    "transCurr": "JPY",
    "crdhldBillCurr": "MYR",
    "transAmt": 1000,
    "bankFee": 0
}

try:
    rate_data = mastercard_get(
        "/conversion-rate",
        params
    )

    if rate_data is not None:
        data = rate_data.get("data", {})

    if not isinstance(data, dict):
        print("Invalid response data.")

    elif data.get("errorCode") is not None:
        print("API Business Status: FAILED")
        print("Error Code:", data.get("errorCode"))
        print("Error Message:", data.get("errorMessage"))

    else:
        print("API Business Status: SUCCESS")
        print("Conversion Rate:", data.get("conversionRate"))
        print("Billing Amount:", data.get("crdhldBillAmt"))
        print("Response Data Keys:", list(data.keys()))

except requests.RequestException as exc:
    print("Network error:", type(exc).__name__)
