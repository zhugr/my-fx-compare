"""No transfers, production endpoints, storage, or public rankings."""
import os
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime
import requests
from visa_mastercard_sandbox.credentials import load_local_env
from visa_mastercard_sandbox.models import FxError, FxSchemaError, FxTransportError, FxBusinessError, money

BASE = 'https://api.wise-sandbox.com/2026Q4'
CURRENCIES = frozenset('MYR USD JPY SGD EUR GBP THB CNY AUD KRW HKD IDR'.split())


def validate(source, target, amount=None):
    if source not in CURRENCIES or target not in CURRENCIES or source == target:
        raise FxError('Select different supported currencies')
    if amount is not None and (not isinstance(amount, str) or not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,2})?', amount) or not Decimal('0.01') <= Decimal(amount) <= Decimal('100000')):
        raise FxError('Amount must be between 0.01 and 100000, at most 2 decimals')


def stamp(value):
    try:
        if not isinstance(value, str): raise ValueError()
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None: raise ValueError()
        return dt.isoformat()
    except ValueError:
        raise FxSchemaError('Missing or invalid timestamp') from None


def nonnegative(value):
    try:
        if isinstance(value, bool): raise ValueError()
        v = Decimal(str(value))
        if not v.is_finite() or v < 0: raise ValueError()
        return str(v)
    except (ValueError, InvalidOperation):
        raise FxSchemaError('Invalid fee') from None


def provenance(product, source, target):
    return dict(provider='wise', environment='sandbox', publishable=False, rankable=False,
                product=product, source=source, target=target, card_quote=False)


def parse_rate(data, source, target):
    validate(source, target)
    if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
        raise FxSchemaError('Expected exactly one rate observation')
    r = data[0]
    if (r.get('source'), r.get('target')) != (source, target):
        raise FxSchemaError('Rate currency mismatch')
    return dict(provenance('market_rate_test', source, target), rate=str(money(r.get('rate'), 'rate')), observed_at=stamp(r.get('time')))


def parse_preview(data, source, target, amount):
    validate(source, target, amount)
    if not isinstance(data, dict) or (data.get('sourceCurrency'), data.get('targetCurrency')) != (source, target):
        raise FxSchemaError('Preview currency mismatch')
    if money(data.get('sourceAmount'), 'sourceAmount') != Decimal(amount):
        raise FxSchemaError('Preview amount mismatch')
    options = data.get('paymentOptions')
    if not isinstance(options, list) or not options or len(options) > 100:
        raise FxSchemaError('Missing payment options')
    result = []
    for p in options:
        if not isinstance(p, dict) or not isinstance(p.get('disabled'), bool):
            raise FxSchemaError('Invalid payment option')
        if p['disabled']: continue
        # Preserve option-specific price; do not infer a card fee or substitute top-level amounts.
        try:
            pi, po = p['payIn'], p['payOut']
            if not all(isinstance(x, str) and re.fullmatch(r'[A-Z0-9_]{1,40}', x) for x in (pi, po)): raise ValueError()
            price = p['price']['total']['value']
            if price['currency'] != source: raise ValueError()
            fee = nonnegative(price['amount'])
            received = money(p['targetAmount'], 'option targetAmount')
            if money(p['sourceAmount'], 'option sourceAmount') != Decimal(amount): raise ValueError()
            if Decimal(fee) > Decimal(amount): raise ValueError()
        except (KeyError, TypeError, ValueError):
            raise FxSchemaError('Incomplete or incompatible payment option') from None
        result.append(dict(pay_in=pi, pay_out=po, total_price=fee, price_currency=source, target_amount=str(received)))
    if not result: raise FxBusinessError('No enabled payment options')
    return dict(provenance('transfer_preview_test', source, target), source_amount=amount,
                rate=str(money(data.get('rate'), 'rate')), created_at=stamp(data.get('createdTime')),
                rate_expires_at=stamp(data.get('rateExpirationTime')), options=result)


def _call(method, path, *, session=None, **kwargs):
    load_local_env()
    # Fixed endpoints; no retries or redirects; ignore proxy/netrc configuration.
    if (method, path) not in {('GET','/rates'), ('POST','/quotes')}:
        raise FxError('Endpoint forbidden')
    def send(client):
        return client.request(method, BASE + path, timeout=20, allow_redirects=False, **kwargs)
    try:
        if session is None:
            with requests.Session() as client:
                client.trust_env = False
                res = send(client)
        else:
            res = send(session)
    except requests.RequestException:
        raise FxTransportError('Wise Sandbox network error; details suppressed') from None
    if res.status_code != 200:
        raise FxTransportError(f'Wise Sandbox HTTP {res.status_code}; no fallback')
    try: return res.json(parse_float=Decimal)
    except ValueError: raise FxSchemaError('Invalid Wise JSON') from None


def current_rate(source, target, *, session=None):
    validate(source, target)
    load_local_env()
    token = os.getenv('WISE_SANDBOX_TOKEN', '').strip()
    if not token or any(c.isspace() for c in token): raise FxError('Set WISE_SANDBOX_TOKEN locally for rate queries')
    data = _call('GET','/rates',session=session,params={'source':source,'target':target},headers={'Authorization':'Bearer '+token,'Accept':'application/json'})
    return parse_rate(data,source,target)


def transfer_preview(source, target, amount, *, session=None):
    validate(source,target,amount)
    data = _call('POST','/quotes',session=session,json={'sourceCurrency':source,'targetCurrency':target,'sourceAmount':float(Decimal(amount))},headers={'Accept':'application/json'})
    return parse_preview(data,source,target,amount)
