"""Bounded in-memory Sandbox quote orchestration. No manual quote writes or publishing."""
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime, timezone, timedelta, date, time as wall_time
from decimal import Decimal
import re
import time
from visa_mastercard_sandbox.models import FxBusinessError, FxTransportError
from visa_mastercard_sandbox.visa import NUMERIC_CODES
from wise_sandbox import adapter
from wise_sandbox_validation import verify, ReviewError

from local_dashboard.issuer_policies import issuer_policy
from local_dashboard.provider_registry import PROVIDERS as REGISTRY, CONNECTED, PolicyDenied, BudgetDenied

PROVIDERS = tuple(p.id for p in REGISTRY)
MYT = timezone(timedelta(hours=8))
TTL = 60
MAX_CACHE = 32
MAX_CALLS_PER_MINUTE = 12

class AutoInput(ValueError): pass

class Engine:
    # Called only under the existing server operation lock.
    def __init__(self, clock=time.monotonic, wall=lambda: datetime.now(timezone.utc), gateway=None):
        self.clock, self.wall = clock, wall
        self.gateway = gateway
        self.cache = OrderedDict()
        self.calls = []

    def run(self, data, card_query, guard):
        if not isinstance(data,dict) or set(data) != {'source','target','amount','date','mode','refresh'}:
            raise AutoInput('Invalid Auto Quotes fields.')
        source,target,amount,day,mode,refresh = (data[k] for k in ('source','target','amount','date','mode','refresh'))
        if not isinstance(source,str) or not isinstance(target,str) or not re.fullmatch('[A-Z]{3}',source) or not re.fullmatch('[A-Z]{3}',target) or source==target:
            raise AutoInput('Choose two different currencies.')
        if not isinstance(amount,str) or not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,2})?',amount) or not Decimal('0.01') <= Decimal(amount) <= Decimal('100000'):
            raise AutoInput('Amount must be 0.01–100000, up to 2 decimal places.')
        if mode not in ('exchange','spending') or type(refresh) is not bool:
            raise AutoInput('Invalid mode or refresh flag.')
        now = self.wall()
        today = now.astimezone(MYT).date().isoformat()
        try:
            if not isinstance(day,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',day) or date.fromisoformat(day)>date.fromisoformat(today): raise ValueError()
        except ValueError:
            raise AutoInput('Select a valid non-future date (MYT).') from None
        guard() # before even serving cached sandbox data
        amount = format(Decimal(amount).normalize(),'f')
        # Source/target are conversion direction, already reversed by the UI for spending.
        context = dict(source=source,target=target,amount=amount,date=day,mode=mode)
        key = (source,target,amount,day,mode,today,self.gateway.revision if self.gateway else 0)
        tick=self.clock()
        cached=self.cache.get(key)
        if not refresh and cached and tick<cached[0] and all(
            now < datetime.fromisoformat(row['display_until'])
            for row in cached[1]['rows'] if row['status'] == 'SANDBOX'
        ):
            self.cache.move_to_end(key)
            return dict(deepcopy(cached[1]), cached=True)
        self.cache.pop(key, None)
        self.calls=[t for t in self.calls if tick-t<60]
        rows=[]
        for provider in PROVIDERS:
            row=dict(provider=provider,status='UNAVAILABLE',publishable=False,rankable=False)
            rows.append(row)
            if provider not in CONNECTED:
                row['reason']='Live issuer rate unavailable. Official fee policy shown separately.'
                row['policy']=issuer_policy(provider,source,target,day,mode)
                continue
            if self.gateway and not self.gateway.enabled(provider):
                row.update(status='DISABLED',reason='Disabled in API Management.'); continue
            supported = adapter.CURRENCIES if provider == 'wise' else NUMERIC_CODES
            if source not in supported or target not in supported:
                row['reason']='Currency pair not supported by local adapter.'; continue
            if provider=='wise' and mode!='exchange':
                row['reason']='Wise transfer preview is not a card spending quote.'; continue
            if provider in ('wise','visa') and day!=today:
                row['reason']='Historical date not supported by this API.'; continue
            if len(self.calls)>=MAX_CALLS_PER_MINUTE:
                row.update(status='RATE_LIMIT',reason='Local Auto Quotes request budget reached; retry later.'); continue
            if self.gateway:
                try:
                    self.gateway.reserve({provider:1})
                except BudgetDenied:
                    row.update(status='RATE_LIMIT',reason='Shared dashboard request budget reached; retry later.'); continue
                except PolicyDenied:
                    row.update(status='DISABLED',reason='Provider disabled by local policy.'); continue
            self.calls.append(self.clock())
            try:
                if provider=='wise':
                    q=adapter.transfer_preview(source,target,amount)
                    options=verify(q,(source,target,amount),self.wall())
                    quote=dict(product='Wise transfer preview',rate=q['rate'],created_at=q['created_at'],expires_at=q['rate_expires_at'],options=[dict(pay_in=a,pay_out=b,fee=str(c),received=str(d),effective_rate=str(e)) for a,b,c,d,e in options],fee_currency=source,card_quote=False)
                else:
                    q=card_query(dict(provider=provider,source=source,target=target,amount=amount,date=None if provider=='visa' else day))
                    if (q.get('publishable') is not False or q.get('environment')!='SANDBOX - TEST DATA ONLY' or q.get('provider')!=provider or q.get('source')!=source or q.get('target')!=target or Decimal(q['source_amount'])!=Decimal(amount)):
                        raise ValueError('Invalid quote provenance')
                    if provider=='mastercard' and q.get('rate_date')!=day: raise ValueError('Incorrect date')
                    for field in ('target_amount','rate_target_per_source'):
                        v=Decimal(q[field]);
                        if not v.is_finite() or v<=0: raise ValueError('Invalid numeric result')
                    quote=dict(product='Mastercard Enhanced network test' if provider=='mastercard' else 'Visa FX PUSH test',rate=q['rate_target_per_source'],received=q['target_amount'],rate_date=q['rate_date'],fee_note='Fees excluded; not issuer quote' if provider=='mastercard' else 'Fees unverified; not retail card quote',card_quote=False)
                # Local display lifetime is independent of any validity asserted by the provider.
                display_until = self.wall() + timedelta(seconds=TTL)
                if provider in ('wise', 'visa'):
                    midnight = datetime.combine(date.fromisoformat(today) + timedelta(days=1), wall_time.min, MYT)
                    display_until = min(display_until, midnight)
                if quote.get('expires_at'):
                    display_until = min(display_until, datetime.fromisoformat(quote['expires_at']))
                row.update(status='SANDBOX', quote=quote, display_until=display_until.isoformat())
            except ReviewError:
                row.update(status='REVIEW',reason='Quote expiry or fee calculation requires review.')
            except FxBusinessError:
                row.update(status='BLOCKED', error_code='PROVIDER_REJECTED',reason='Provider rejected this pair, product or date. No fallback rate used.')
                if provider=='mastercard':
                    row['diagnostic_date']='2026-12-04'
            except FxTransportError as exc:
                # Only classify known safe HTTP status codes; never expose raw error text.
                match=re.search(r'HTTP (401|403|429)\b',str(exc))
                code=match.group(1) if match else None
                reason={'401':'Authentication rejected (HTTP 401).','403':'Access denied (HTTP 403).','429':'Provider request limit (HTTP 429).'}.get(code,'Network, TLS or HTTP request failed.')
                row.update(status='BLOCKED',error_code={'401':'AUTH','403':'ACCESS','429':'PROVIDER_LIMIT'}.get(code,'NETWORK'),reason=reason)
            except Exception:
                row.update(status='ERROR',reason='Local configuration or response validation failed.')
        now = self.wall()
        for row in rows:
            if row['status'] == 'SANDBOX' and datetime.fromisoformat(row['display_until']) <= now:
                row.update(status='EXPIRED', reason='Preview expired; refresh to request another.')
                del row['quote']
        result=dict(context=context,rows=rows,environment='sandbox',publishable=False,rankable=False,cached=False)
        # Cache only successful or permanently inapplicable batches. Failures stay visible.
        if all(r['status'] in ('SANDBOX','UNAVAILABLE','DISABLED') for r in rows):
            ttl = min(
                ((datetime.fromisoformat(row['display_until']) - now).total_seconds()
                 for row in rows if row['status'] == 'SANDBOX'),
                default=TTL,
            )
            if ttl>0:
                self.cache[key]=(self.clock()+ttl,deepcopy(result)); self.cache.move_to_end(key)
                while len(self.cache)>MAX_CACHE: self.cache.popitem(last=False)
        return result
