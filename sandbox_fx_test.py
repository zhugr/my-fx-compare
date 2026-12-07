"""Interactive local-only Sandbox runner. Do not copy this under a public static directory."""
import argparse
from decimal import Decimal, InvalidOperation
from visa_mastercard_sandbox.models import FxRequest, FxError
from visa_mastercard_sandbox.credentials import visa_credentials, mastercard_credentials


def main():
    parser = argparse.ArgumentParser(description='Local Visa/Mastercard Sandbox FX test. Not live rates.')
    parser.add_argument('--provider', choices=['visa', 'mastercard'], required=True)
    parser.add_argument('--from-currency', dest='source', default='JPY')
    parser.add_argument('--to-currency', dest='target', default='MYR')
    parser.add_argument('--amount', default='1000')
    parser.add_argument('--date', default=None, help='YYYY-MM-DD. Required for Mastercard, unsupported in this Visa sandbox adapter.')
    args = parser.parse_args()
    try:
        req = FxRequest(args.source.upper(), args.target.upper(), Decimal(args.amount), args.date)
    except (FxError, InvalidOperation) as exc:
        parser.error(str(exc))

    print('*** SANDBOX TEST ONLY — NOT REAL RATES — NEVER PUBLISH ***')
    try:
        if args.provider == 'visa':
            from visa_mastercard_sandbox.visa import visa_quote
            cert, key, username, password = visa_credentials()
            quote = visa_quote(req, cert, key, username, password)
        else:
            from visa_mastercard_sandbox.mastercard import mastercard_quote
            p12, consumer_key, password = mastercard_credentials()
            quote = mastercard_quote(req, p12, consumer_key, password)
        print('Status: VALID SANDBOX RESPONSE')
        for key, val in quote.summary().items():
            print(f'{key}: {val}')
    except FxError as exc:
        print('Status: FAILED')
        print('Reason:', exc)
        raise SystemExit(1)

if __name__ == '__main__':
    main()
