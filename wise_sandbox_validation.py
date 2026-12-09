"""Bounded, local-only Wise transfer-preview verification. No files or live transfers."""
import argparse
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from wise_sandbox import adapter
from visa_mastercard_sandbox.models import FxError, FxTransportError, FxBusinessError

CASES = (('MYR','JPY','1000'), ('MYR','SGD','1000'), ('MYR','USD','1000'),
         ('MYR','THB','1000'), ('MYR','EUR','1000'), ('JPY','MYR','10000'), ('SGD','MYR','100'))
MAX_QUERIES = 7

class CheckError(ValueError): pass
class ReviewError(ValueError): pass

def number(value):
    if not isinstance(value, str): raise CheckError('Expected normalized decimal string')
    try: n = Decimal(value)
    except InvalidOperation: raise CheckError('Invalid number') from None
    if not n.is_finite(): raise CheckError('Nonfinite number')
    return n

def timestamp(value):
    try:
        d = datetime.fromisoformat(value)
        if d.utcoffset() is None: raise ValueError()
        return d
    except (TypeError, ValueError): raise CheckError('Invalid timestamp') from None

def verify(q, case, now):
    source,target,amount = case
    if not isinstance(q,dict) or any(q.get(k) != v for k,v in {'provider':'wise','environment':'sandbox','product':'transfer_preview_test','source':source,'target':target}.items()):
        raise CheckError('Wrong quote provenance or pair')
    if any(q.get(k) is not False for k in ('publishable','rankable','card_quote')): raise CheckError('Unsafe quote flags')
    sent=number(q.get('source_amount')); rate=number(q.get('rate'))
    if sent != Decimal(amount) or rate <= 0: raise CheckError('Wrong amount or rate')
    created=timestamp(q.get('created_at')); expires=timestamp(q.get('rate_expires_at'))
    if expires <= created: raise CheckError('Invalid expiry order')
    if expires <= now or created > now+timedelta(minutes=5): raise ReviewError('Expired quote or clock mismatch')
    options=q.get('options')
    if not isinstance(options,list) or not 1 <= len(options) <= 100: raise CheckError('Missing options')
    output=[]; review=False
    for p in options:
        if not isinstance(p,dict) or p.get('price_currency') != source: raise CheckError('Wrong fee currency')
        if any(not isinstance(p.get(k),str) or not p[k] or len(p[k])>40 or not all(c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for c in p[k]) for k in ('pay_in','pay_out')): raise CheckError('Invalid payment method')
        fee=number(p.get('total_price')); received=number(p.get('target_amount'))
        if not 0 <= fee < sent or received <= 0: raise CheckError('Invalid fee or amount')
        # Diagnostic only: assumes total price deducted from source amount. Different
        # pricing semantics need review, not an invented correction or quote rejection.
        unit=Decimal('1') if target=='JPY' else Decimal('0.01')
        rate_rounding=Decimal(1).scaleb(rate.as_tuple().exponent)/2
        tolerance=unit+(sent-fee)*rate_rounding
        if abs(received-(sent-fee)*rate)>tolerance: review=True
        output.append((p['pay_in'],p['pay_out'],fee,received,received/sent))
    if review: raise ReviewError('Fee-deduction arithmetic differs; verify pricing semantics')
    return output

def run(*, preview=None, clock=None):
    if preview is None: preview=adapter.transfer_preview
    if clock is None: clock=lambda: datetime.now(timezone.utc)
    if len(CASES)!=MAX_QUERIES or len(set(CASES))!=MAX_QUERIES: raise RuntimeError('Invalid matrix')
    rows=[]
    for case in CASES:
        label=f'{case[0]}->{case[1]} {case[2]}'
        try:
            q=preview(*case); opts=verify(q,case,clock())
            rows.append(('PASS',label,opts))
        except (FxTransportError,FxBusinessError): rows.append(('BLOCKED',label,[]))
        except ReviewError: rows.append(('REVIEW',label,[]))
        except (FxError,CheckError,ArithmeticError): rows.append(('FAIL',label,[]))
        except Exception: rows.append(('FAIL',label,[]))
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--live',action='store_true',help='Allow up to seven actual Sandbox preview requests'); args=p.parse_args()
    print('WISE SANDBOX ONLY | transfer previews | not card quotes | never publish or rank')
    if not args.live:
        print('No network requests. Run with --live to validate seven routes.'); return 0
    try: adapter.load_local_env()
    except Exception:
        print('BLOCKED: local Sandbox configuration invalid'); return 1
    rows=run()
    for state,label,opts in rows:
        print(f'[{state}] {label}')
        for payin,payout,fee,received,effective in opts:
            print(f'  {payin}/{payout}: fee={fee}, received={received}, effective={effective:.8f}')
    counts={k:sum(r[0]==k for r in rows) for k in ('PASS','BLOCKED','REVIEW','FAIL')}
    print('Summary: '+', '.join(f'{k}={v}' for k,v in counts.items()))
    print('Complete PASS' if counts['PASS']==MAX_QUERIES else 'INCOMPLETE / NOT PASS')
    return 0 if counts['PASS']==MAX_QUERIES else 1

if __name__=='__main__': raise SystemExit(main())
