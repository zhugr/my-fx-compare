
from pathlib import Path
from getpass import getpass
import requests

# ==========================================
# 1. Visa Sandbox Certificate Configuration
# ==========================================

BASE = Path(__file__).resolve().parent
CERT_DIR = BASE / ".secrets" / "visa"

CERT = CERT_DIR / "cert.pem"
KEYS = list(CERT_DIR.glob("privateKey-*.pem"))

if not CERT.is_file():
    raise SystemExit("Visa certificate not found.")

if len(KEYS) != 1:
    raise SystemExit(
        f"Expected one private key, found {len(KEYS)}."
    )

KEY = KEYS[0]

print("Visa Sandbox Certificate: FOUND")
print("Visa Sandbox Private Key: FOUND")

# ==========================================
# 2. Visa Sandbox Authentication
# ==========================================

username = input("Visa Sandbox Username: ").strip()
password = getpass("Visa Sandbox Password: ")

# ==========================================
# 3. Visa Foreign Exchange Rates API
# ==========================================

URL = (
    "https://sandbox.api.visa.com"
    "/forexrates/v2/foreignexchangerates"
)

# Test MYR to JPY
payload = {
    "rateProductCode": "A",
    "sourceCurrencyCode": "458",
    "destinationCurrencyCode": "392",
    "sourceAmount": "1000.00",
    "transactionType": "PUSH"
}

# ==========================================
# 4. Send API Request
# ==========================================

try:
    response = requests.post(
        URL,
        auth=(username, password),
        cert=(str(CERT), str(KEY)),
        json=payload,
        timeout=30
    )

    print("\nHTTP Status:", response.status_code)

    # ======================================
    # 5. Check Response
    # ======================================

    if response.ok:
        data = response.json()

        print("\nVisa FX Sandbox API: SUCCESS")
        print("Rate Product:", data.get("rateProductCode"))
        print("Conversion Rate:", data.get("conversionRate"))
        print("Destination Amount:", data.get("destinationAmount"))

        print(
            "\nNote: Sandbox rates are test data, "
            "not real exchange rates."
        )

    else:
        print("\nVisa FX API request failed.")
        print("HTTP Status:", response.status_code)
        print(
            "Check Foreign Exchange Rates API "
            "permissions and request parameters."
        )

except requests.exceptions.SSLError:
    print("\nSSL Error: Check certificate and private key.")

except requests.exceptions.Timeout:
    print("\nConnection timed out.")

except requests.exceptions.RequestException as exc:
    print("\nConnection failed:", type(exc).__name__)
