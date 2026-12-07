
from pathlib import Path
from getpass import getpass
from datetime import datetime
import requests

import oauth1.authenticationutils as authenticationutils
from oauth1.oauth import OAuth

BASE = Path(__file__).resolve().parent
KEY_FILE = BASE / ".secrets" / "mastercard" / "sbx_signing.p12"

API_BASE = (
    "https://sandbox.api.mastercard.com"
    "/enhanced/settlement/currencyrate"
)

if not KEY_FILE.is_file():
    raise SystemExit("Signing key not found.")

consumer_key = input("Mastercard Consumer Key: ").strip()
password = getpass("Mastercard Keystore Password: ")

signing_key = authenticationutils.load_signing_key(
    str(KEY_FILE), password
)

def api_get(path, params=None):
    request = requests.Request(
        "GET",
        API_BASE + path,
        params=params,
        headers={"Accept": "application/json"}
    ).prepare()

    request.headers["Authorization"] = (
        OAuth.get_authorization_header(
            request.url,
            "GET",
            None,
            consumer_key,
            signing_key
        )
    )

    with requests.Session() as session:
        response = session.send(
            request,
            timeout=30,
            allow_redirects=False
        )

    print("HTTP Status:", response.status_code)

    if not response.ok:
        print("HTTP request failed.")
        return None

    try:
        return response.json()
    except ValueError:
        print("Non-JSON response.")
        return None


test_date = input(
    "Rate date (default 2026-12-04): "
).strip() or "2026-12-04"

try:
    datetime.strptime(test_date, "%Y-%m-%d")
except ValueError:
    raise SystemExit("Invalid date.")

print("\n=== TEST 1: Enhanced Rate Status ===")

status = api_get(
    "/subscribed/rate-statuses",
    {"request_date": test_date}
)

if isinstance(status, dict):
    data = status.get("data", {})

    if isinstance(data, dict):
        print("Rate Date:", data.get("rateDate"))

        for name in ["mastercardRateIssued", "ecbRateIssued"]:
            item = data.get(name, {})
            if isinstance(item, dict):
                print(name + ":", item.get("status"))
                print("Reason:", item.get("reasonCode"))
                print("Message:", item.get("message"))


print("\n=== TEST 2: Enhanced Conversion ===")

result = api_get(
    "/subscribed/summary-rates",
    {
        "rate_date": test_date,
        "trans_curr": "JPY",
        "trans_amt": "1000",
        "crdhld_bill_curr": "MYR",
        "bank_fee_pct": "0",
        "bank_fee_fixed": "0"
    }
)

if isinstance(result, dict):
    data = result.get("data", {})

    if isinstance(data, dict):
        print("Rate Date:", data.get("rateDate"))

        mc = data.get("mastercard", {})

        if isinstance(mc, dict):
            for field in [
                "mastercardConvRateExclAllFees",
                "crdhldBillAmtExclAllFees",
                "crdhldBillAmtInclAllFees",
                "mastercardFxRateDate",
                "reasonCode",
                "message"
            ]:
                if field in mc:
                    print(field + ":", mc[field])

        if result.get("name"):
            print("Response Name:", result["name"])

        if result.get("description"):
            print("Description:", result["description"])

print("\nSandbox data is for testing only.")
