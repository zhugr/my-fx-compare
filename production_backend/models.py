"""Validated inputs and normalized transfer previews for the public API."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import re


CURRENCIES = frozenset(('MYR', 'JPY', 'SGD', 'USD', 'THB', 'EUR'))
PRODUCTS = {('wise', 'transfer_preview'): 'https://wise.com/my/send-money/'}
FIELDS = {'provider', 'product', 'source', 'target', 'amount', 'side', 'pay_in', 'pay_out'}
AMOUNT = re.compile(r'[0-9]{1,6}(?:\.[0-9]{1,2})?')


def respects_minor_units(value, currency):
    return value % (Decimal(1) if currency == 'JPY' else Decimal('0.01')) == 0


@dataclass(frozen=True)
class QuoteRequest:
    provider: str
    product: str
    source: str
    target: str
    amount: Decimal
    side: str
    pay_in: str
    pay_out: str

    @property
    def key(self):
        return self.provider, self.product

    @property
    def scope(self):
        return ':'.join((self.source, self.target, self.side, self.pay_in, self.pay_out))

    @classmethod
    def parse(cls, values):
        if (not isinstance(values, dict) or set(values) != FIELDS
                or any(not isinstance(value, str) for value in values.values())):
            raise ValueError('Invalid request.')
        source, target = values['source'], values['target']
        if ((values['provider'], values['product']) not in PRODUCTS
                or source not in CURRENCIES or target not in CURRENCIES or source == target
                or values['side'] not in ('send', 'receive')
                or values['pay_in'] not in ('bank_transfer', 'fpx')
                or (values['pay_in'] == 'fpx' and source != 'MYR')
                or values['pay_out'] != 'bank_transfer'
                or AMOUNT.fullmatch(values['amount']) is None):
            raise ValueError('Invalid request.')
        amount = Decimal(values['amount'])
        fixed_currency = source if values['side'] == 'send' else target
        if not Decimal('0.01') <= amount <= Decimal('100000') or not respects_minor_units(amount, fixed_currency):
            raise ValueError('Invalid amount.')
        return cls(**(values | {'amount': amount}))


@dataclass(frozen=True)
class TransferPreview:
    request: QuoteRequest
    environment: str
    rate: Decimal
    send: Decimal
    receive: Decimal
    fee: Decimal
    fee_currency: str
    observed_at: datetime
    expires_at: datetime

    def as_public(self, request, now, max_age, authorized_until):
        if (self.request != request or self.environment != 'production'
                or self.fee_currency != request.source):
            raise ValueError('Invalid quote provenance.')
        for value in (self.rate, self.send, self.receive, self.fee):
            if (not isinstance(value, Decimal) or not value.is_finite()
                    or not Decimal('0') <= value <= Decimal('1000000000')
                    or value.as_tuple().exponent < -12):
                raise ValueError('Invalid quote values.')
        if (not self.rate or not self.send or not self.receive or self.fee >= self.send
                or (self.send if request.side == 'send' else self.receive) != request.amount
                or not respects_minor_units(self.send, request.source)
                or not respects_minor_units(self.fee, request.source)
                or not respects_minor_units(self.receive, request.target)):
            raise ValueError('Invalid quote amounts.')
        if any(not isinstance(value, datetime) or value.utcoffset() is None
               for value in (self.observed_at, self.expires_at)):
            raise ValueError('Invalid quote timestamps.')
        expiry = min(self.expires_at, self.observed_at + timedelta(seconds=max_age), authorized_until)
        if not self.observed_at <= now < expiry:
            raise ValueError('Quote expired or not yet effective.')
        return {
            'provider': request.provider, 'product': request.product, 'environment': 'production',
            'quote_kind': 'indicative_transfer_preview', 'rankable': False,
            'source': request.source, 'target': request.target, 'side': request.side,
            'pay_in': request.pay_in, 'pay_out': request.pay_out,
            'rate': format(self.rate, 'f'), 'send_amount': format(self.send, 'f'),
            'receive_amount': format(self.receive, 'f'), 'fee': format(self.fee, 'f'),
            'fee_currency': self.fee_currency, 'observed_at': self.observed_at.isoformat(),
            'expires_at': expiry.isoformat(), 'source_url': PRODUCTS[request.key],
        }
