"""Interactive local-only Sandbox runner. Do not copy this under a public static directory."""
import argparse
from decimal import Decimal, InvalidOperation
from getpass import getpass
from pathlib import Path
from visa_mastercard_sandbox.models import FxRequest, FxError

ROOT = Path(__file__).resolve().parent
SECRETS = ROOT / '.secrets'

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
            visa_dir = SECRETS / 'visa'
            keys = list(visa_dir.glob('privateKey-*.pem'))
            if len(keys) != 1:
                raise FxError('Expected exactly one Visa privateKey-*.pem file')
            quote = visa_quote(req, visa_dir / 'cert.pem', keys[0],
                               input('Visa Sandbox Username: ').strip(), getpass('Visa Sandbox Password: '))
        else:
            from visa_mastercard_sandbox.mastercard import mastercard_quote
            quote = mastercard_quote(req, SECRETS / 'mastercard' / 'sbx_signing.p12',
                                      input('Mastercard Consumer Key: ').strip(),
                                      getpass('Mastercard Keystore Password: '))
        print('Status: VALID SANDBOX RESPONSE')
        for key, val in quote.summary().items():
            print(f'{key}: {val}')
    except FxError as exc:
        print('Status: FAILED')
        print('Reason:', exc)
        raise SystemExit(1)

if __name__ == '__main__':
    main()
