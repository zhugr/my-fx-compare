"""Explicit local Wise Sandbox probe. No API calls without --live."""
import argparse
import json
from wise_sandbox.adapter import current_rate, transfer_preview
from visa_mastercard_sandbox.models import FxError
from local_dashboard.server import assert_safe_location

def main():
    p=argparse.ArgumentParser(description='Wise Sandbox only; no transfers or card quotes')
    p.add_argument('--live', action='store_true', required=True, help='Explicitly authorize one Sandbox HTTP request')
    p.add_argument('--mode',choices=['preview','rate'],default='preview')
    p.add_argument('--from-currency',default='MYR')
    p.add_argument('--to-currency',default='JPY')
    p.add_argument('--amount',default='1000')
    a=p.parse_args()
    try:
        assert_safe_location()
        q=transfer_preview(a.from_currency,a.to_currency,a.amount) if a.mode=='preview' else current_rate(a.from_currency,a.to_currency)
        print(json.dumps(q,indent=2,ensure_ascii=False)); return 0
    except (FxError,RuntimeError) as e:
        print('NOT PASS:',str(e)); return 1
    except Exception:
        print('NOT PASS: unexpected local error; details suppressed'); return 1
if __name__=='__main__': raise SystemExit(main())
