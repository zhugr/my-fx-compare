"""Local-only V0.4 multi-pair Sandbox verification; never exports quotes to the site.

Run: python sandbox_fx_validation.py            # safe offline fixtures and validations
     python sandbox_fx_validation.py --live     # additionally call authorized Sandbox APIs
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from getpass import getpass
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from visa_mastercard_sandbox.models import FxRequest, FxError, FxBusinessError, FxSchemaError
from visa_mastercard_sandbox.mastercard import parse_mastercard
from visa_mastercard_sandbox.visa import parse_visa, NUMERIC_CODES

BASE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parent

load_dotenv(BASE / ".env")

visa_username = os.getenv("VISA_SANDBOX_USERNAME")
visa_password = os.getenv("VISA_SANDBOX_PASSWORD")

mastercard_consumer_key = os.getenv("MASTERCARD_CONSUMER_KEY")
mastercard_password = os.getenv("MASTERCARD_KEYSTORE_PASSWORD")

# Deliberately small bounded test matrix. Visa has no verified historical date parameter.
VISA_CASES = (("MYR", "JPY", "1000"), ("MYR", "USD", "100"), ("SGD", "MYR", "100"))
MC_CASES = (("JPY", "MYR", "1000", "2026-12-04"),
            ("MYR", "JPY", "100", "2026-12-04"),
            ("USD", "MYR", "10.50", "2026-12-04"))
# Explicitly experimental: restricted date ranges may legitimately reject these.
MC_HISTORY = (("JPY", "MYR", "1000", "2026-12-03"),)
MAX_QUERIES = len(VISA_CASES) + len(MC_CASES) + len(MC_HISTORY)

@dataclass(frozen=True)
class Check:
    name: str
    status: str  # PASS, FAIL, BLOCKED, SKIP
    detail: str


def validate_quote(q, req: FxRequest, *, require_date: bool) -> None:
    """Check normalized data and reject responses with incompatible semantics."""
    if q.environment != 'sandbox' or q.summary().get('publishable') is not False:
        raise FxSchemaError('Sandbox/production isolation failed')
    if q.source != req.source or q.target != req.target or q.source_amount != req.amount:
        raise FxSchemaError('Currency direction or source amount mismatch')
    if not q.rate.is_finite() or not q.target_amount.is_finite() or q.rate <= 0 or q.target_amount <= 0:
        raise FxSchemaError('Non-finite or non-positive quote')
    if require_date and (not q.rate_date or q.rate_date != req.requested_date):
        raise FxSchemaError('Effective rate date mismatch')
    if not require_date and q.rate_date is None and req.requested_date is not None:
        raise FxSchemaError('Unverified historical rate date')
    # Permit JPY or other zero-decimal currencies to round to nearest whole unit.
    # A strict equality check would incorrectly reject the verified Visa sample.
    expected = req.amount * q.rate
    tolerance = Decimal('1') if q.target in {'JPY', 'KRW', 'VND'} else Decimal('0.02')
    if abs(q.target_amount - expected) > tolerance:
        raise FxSchemaError('Converted amount inconsistent with rate (outside rounding tolerance)')


def check_offline() -> list[Check]:
    results = []
    def run(name: str, fn: Callable[[], None]):
        try:
            fn()
            results.append(Check(name, 'PASS', 'validated'))
        except Exception as exc:
            # Never include raw exception values from network or credentials.
            results.append(Check(name, 'FAIL', type(exc).__name__))

    def visa_fixture():
        req = FxRequest('MYR', 'JPY', Decimal('1000'))
        q = parse_visa({'rateProductCode':'A', 'conversionRate':'30.51352', 'destinationAmount':'30514'}, req)
        validate_quote(q, req, require_date=False)
    run('visa_fixture_rounding', visa_fixture)

    def mastercard_fixture():
        req = FxRequest('JPY', 'MYR', Decimal('1000'), '2026-12-04')
        q = parse_mastercard({'data': {'rateDate':'2026-12-04', 'mastercard': {
            'mastercardConvRateExclAllFees':'0.0288192', 'crdhldBillAmtExclAllFees':'28.8192',
            'mastercardFxRateDate':'2026-12-04'}}}, req)
        validate_quote(q, req, require_date=True)
    run('mastercard_fixture_date_amount', mastercard_fixture)

    def business_error():
        req = FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        try:
            parse_mastercard({'data':{'errorCode':401,'errorMessage':'outside historical range'}},req)
        except FxBusinessError:
            return
        raise AssertionError('Business 401 accepted as quote')
    run('http_200_business_error_fails_closed', business_error)

    def invalid_values():
        req = FxRequest('MYR','JPY',Decimal('100'))
        for value in ('NaN','Infinity','-1','0'):
            try:
                parse_visa({'conversionRate':value,'destinationAmount':100},req)
            except FxSchemaError:
                continue
            raise AssertionError('Invalid rate accepted')
    run('invalid_rate_fails_closed', invalid_values)

    def invalid_inputs():
        for v in ('0','-1','NaN','Infinity'):
            try:
                FxRequest('MYR','JPY',Decimal(v))
            except FxError:
                continue
            raise AssertionError('Bad amount accepted')
        try:
            FxRequest('MYR','JPY',Decimal('1'),'2026-02-30')
        except FxError:
            return
        raise AssertionError('Bad date accepted')
    run('amount_date_boundary_checks', invalid_inputs)

    def unsafe_history():
        req = FxRequest('MYR','JPY',Decimal('1'),'2026-12-04')
        try:
            validate_quote(parse_visa({'conversionRate':30,'destinationAmount':30},req),req,require_date=False)
        except FxSchemaError:
            return
        raise AssertionError('Undated Visa response accepted as history')
    run('visa_undated_historical_rejected', unsafe_history)

    def fee_protection():
        req = FxRequest('JPY','MYR',Decimal('1000'),'2026-12-04')
        q = parse_mastercard({'data':{'mastercard':{
            'mastercardConvRateExclAllFees':'.02','crdhldBillAmtExclAllFees':'20',
            'crdhldBillAmtInclAllFees':'22', 'mastercardFxRateDate':'2026-12-04'}}},req)
        if q.target_amount != Decimal('20') or 'Excludes all fees' not in q.fee_note:
            raise AssertionError('Fee-inclusive amount used')
    run('mastercard_fee_exclusion', fee_protection)

    def matrix_valid():
        assert len(VISA_CASES)==3 and len(MC_CASES)==3 and len(MC_HISTORY)==1
        for a,b,value in VISA_CASES:
            assert a in NUMERIC_CODES and b in NUMERIC_CODES
            FxRequest(a,b,Decimal(value))
        for a,b,value,day in MC_CASES+MC_HISTORY:
            FxRequest(a,b,Decimal(value),day)
    run('bounded_multi_currency_matrix', matrix_valid)
    return results


def load_credentials():
    secrets = ROOT / '.secrets'
    cert_dir = secrets / 'visa'
    visa_keys = list(cert_dir.glob('privateKey-*.pem'))
    if not (cert_dir/'cert.pem').is_file() or len(visa_keys)!=1:
        raise FxError('Expected one local Visa cert.pem and privateKey-*.pem')
    p12 = secrets/'mastercard'/'sbx_signing.p12'
    if not p12.is_file():
        raise FxError('Local Mastercard .p12 not found')
    print('Credentials found locally. Do not paste credentials into chats or logs.')
    visa_user = input('Visa Sandbox Username: ').strip()
    visa_password = getpass('Visa Sandbox Password: ')
    mc_key = input('Mastercard Sandbox Consumer Key: ').strip()
    mc_password = getpass('Mastercard Keystore Password: ')
    if not all((visa_user,visa_password,mc_key,mc_password)):
        raise FxError('Missing credentials')
    return (cert_dir/'cert.pem',visa_keys[0],visa_user,visa_password,p12,mc_key,mc_password)


def check_live(include_history: bool) -> list[Check]:
    from visa_mastercard_sandbox.visa import visa_quote
    from visa_mastercard_sandbox.mastercard import mastercard_quote
    creds = load_credentials()
    cert,key,user,password,p12,consumer,keystore_password = creds
    results = []
    print('Live Sandbox request cap:', MAX_QUERIES)

    for source,target,amount in VISA_CASES:
        name=f'visa_{source}_{target}_{amount}'
        req=FxRequest(source,target,Decimal(amount))
        try:
            quote=visa_quote(req,cert,key,user,password)
            validate_quote(quote,req,require_date=False)
            results.append(Check(name,'PASS','Sandbox FX parsed; effective date not reported'))
        except FxBusinessError:
            results.append(Check(name,'BLOCKED','API rejected test parameters'))
        except FxError as exc:
            results.append(Check(name,'FAIL',str(exc)))
        except Exception:
            results.append(Check(name,'FAIL','Unexpected exception (details suppressed)'))

    cases=MC_CASES+(MC_HISTORY if include_history else ())
    for source,target,amount,day in cases:
        name=f'mastercard_{source}_{target}_{amount}_{day}'
        req=FxRequest(source,target,Decimal(amount),day)
        try:
            quote=mastercard_quote(req,p12,consumer,keystore_password)
            validate_quote(quote,req,require_date=True)
            results.append(Check(name,'PASS','Sandbox FX parsed; date matches'))
        except FxBusinessError:
            results.append(Check(name,'BLOCKED','Provider rate/date not available'))
        except FxError as exc:
            results.append(Check(name,'FAIL',str(exc)))
        except Exception:
            results.append(Check(name,'FAIL','Unexpected exception (details suppressed)'))
    return results


def main() -> int:
    parser=argparse.ArgumentParser(description='Local-only Mastercard/Visa Sandbox verification')
    parser.add_argument('--live',action='store_true',help='Enable bounded API calls to the Sandbox; prompts locally for secrets')
    parser.add_argument('--history',action='store_true',help='Also try one experimental Mastercard historical date (requires --live)')
    args=parser.parse_args()
    if args.history and not args.live:
        parser.error('--history requires --live')
    print('MY FX Compare V0.4 | SANDBOX ONLY | NOT LIVE FX RATES | NEVER PUBLISH')
    print('Offline fixture checks:')
    results=check_offline()
    if args.live:
        print('Live Sandbox validation (bounded cases, no raw payloads):')
        try:
            results.extend(check_live(args.history))
        except FxError as exc:
            results.append(Check('credentials','FAIL',str(exc)))
    else:
        print('API calls skipped. Use --live to request Sandbox data.')
    for result in results:
        print(f'[{result.status:7}] {result.name}: {result.detail}')
    counts={status:sum(x.status==status for x in results) for status in ('PASS','FAIL','BLOCKED','SKIP')}
    print('Summary:', ', '.join(f'{key}={value}' for key,value in counts.items()))
    print('Sandbox responses are test data. No rates saved, ranked, or published.')
    return 1 if counts['FAIL'] else 0

if __name__=='__main__':
    raise SystemExit(main())
