"""Local provider observations. The only ingestion route is explicitly manual."""
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import re
import sqlite3

from local_dashboard.auto_quotes import MYT
from local_dashboard.fee_engine import CARD, TRANSFER, WALLET, fee_adjusted_amount
from visa_mastercard_sandbox.visa import NUMERIC_CODES


# Retail products whose observations can be attributed to the named provider.
PRODUCTS = {
    'youtrip_wallet': ('YouTrip Malaysia', WALLET),
    'youtrip_card': ('YouTrip Malaysia', CARD),
    'wise_transfer': ('Wise Malaysia', TRANSFER),
    'wise_card': ('Wise Malaysia', CARD),
    'tng_everyday': ('TNG Visa Everyday Card', CARD),
    'tng_travel': ('TNG Visa Travel Card', CARD),
    'gxbank_card': ('GX Debit Card', CARD),
}
MYR_BILLED_PRODUCTS = ('tng_everyday', 'tng_travel', 'gxbank_card')
EVIDENCE = ('provider_quote', 'settled_transaction')
HISTORY_CURRENCIES = set(NUMERIC_CODES) | {'TWD', 'CAD', 'CHF', 'NZD', 'PHP'}
CONTEXT = ('date', 'source', 'target', 'amount', 'mode', 'method', 'evidence')
MONEY = re.compile(r'[0-9]{1,9}(?:\.[0-9]{1,6})?')
LIMIT = 50
SCHEMA = """
CREATE TABLE provider_observations (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    amount TEXT NOT NULL,
    mode TEXT NOT NULL,
    method TEXT NOT NULL,
    evidence TEXT NOT NULL,
    product TEXT NOT NULL,
    observed_amount TEXT NOT NULL,
    separate_fee TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    UNIQUE(date, source, target, amount, mode, method, evidence, product, observed_amount, separate_fee)
)
"""


class HistoryInput(ValueError):
    pass


def money_value(raw, *, zero=False):
    if not isinstance(raw, str) or MONEY.fullmatch(raw) is None:
        raise HistoryInput('Enter a decimal amount with at most six fractional digits.')
    value = Decimal(raw)
    if not zero and not value:
        raise HistoryInput('Enter a positive amount.')
    return value


def decimal_text(value):
    return format(value.normalize(), 'f')


class History:
    def __init__(self, path, now=lambda: datetime.now(timezone.utc)):
        self.path = Path(path).absolute()
        self.now = now

    def _context(self, data):
        day, source, target, amount, mode, method, evidence = (data[k] for k in CONTEXT)
        try:
            selected = date.fromisoformat(day)
            if selected.isoformat() != day or selected > self.now().astimezone(MYT).date():
                raise ValueError
        except (TypeError, ValueError):
            raise HistoryInput('Choose a valid observation date, no later than today in Malaysia.') from None
        if any(not isinstance(c, str) or c not in HISTORY_CURRENCIES for c in (source, target)) or source == target:
            raise HistoryInput('Choose two different supported currencies.')
        if mode not in ('spending', 'exchange') or method not in (CARD, WALLET, TRANSFER) or ((mode == 'spending') != (method == CARD)):
            raise HistoryInput('Choose a payment method supported in this mode.')
        if evidence not in EVIDENCE:
            raise HistoryInput('Choose the source of the observation.')
        return (day, source, target, decimal_text(money_value(amount)), mode, method, evidence)

    def _connect(self):
        for path in (self.path.parent, self.path, self.path.with_name(self.path.name + '-journal')):
            if path.is_symlink() or path.resolve() != path or {'wwwroot', 'htdocs', 'public_html'}.intersection(p.lower() for p in path.parts):
                raise OSError('Unsafe local history location.')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.path, timeout=3, isolation_level=None)

    def _migrate(self, db):
        version, = db.execute('PRAGMA user_version').fetchone()
        if version == 0:
            db.execute(SCHEMA)
            db.execute('PRAGMA user_version = 1')
        elif version != 1:
            raise OSError('Unsupported local history database version.')

    def run(self, data, *, save=False):
        expected = set(CONTEXT)
        if save:
            expected.update(('product', 'observed_amount', 'separate_fee', 'confirm'))
        if set(data) != expected:
            raise HistoryInput('Unexpected provider history fields.')
        context = self._context(data)
        if save:
            product = data['product']
            if not isinstance(product, str) or product not in PRODUCTS or PRODUCTS[product][1] != data['method']:
                raise HistoryInput('Choose a product supported for this payment method.')
            if product in MYR_BILLED_PRODUCTS and data['target'] != 'MYR':
                raise HistoryInput('This product bills in MYR.')
            if data['confirm'] is not True:
                raise HistoryInput('Confirm this is an actual provider observation.')
            observed = money_value(data['observed_amount'])
            fee = money_value(data['separate_fee'], zero=True)
            try:
                fee_adjusted_amount(data['mode'], observed, fixed=fee)
            except ValueError as exc:
                raise HistoryInput(str(exc)) from None
        if not save and not self.path.exists():
            return dict(context=dict(zip(CONTEXT, context)), rows=[], truncated=False)
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._migrate(db)
            if save:
                db.execute("""
                    INSERT INTO provider_observations (
                        date, source, target, amount, mode, method, evidence, product,
                        observed_amount, separate_fee, recorded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT DO NOTHING
                """, (*context, product, decimal_text(observed), decimal_text(fee), self.now().isoformat()))
            observations = db.execute("""
                SELECT product, observed_amount, separate_fee, recorded_at
                FROM provider_observations
                WHERE date=? AND source=? AND target=? AND amount=? AND mode=? AND method=? AND evidence=?
                  AND (target = 'MYR' OR product NOT IN (?, ?, ?))
                ORDER BY id DESC
                LIMIT ?
            """, (*context, *MYR_BILLED_PRODUCTS, LIMIT + 1)).fetchall()
        rows = []
        for product, observed, fee, recorded in observations[:LIMIT]:
            total = fee_adjusted_amount(data['mode'], Decimal(observed), fixed=Decimal(fee))
            rows.append(dict(
                product=product, name=PRODUCTS[product][0], observed_amount=observed, separate_fee=fee,
                total=decimal_text(total), effective_rate=decimal_text(total / Decimal(context[3])),
                recorded_at=recorded, provenance='user_observation', publishable=False,
            ))
        rows.sort(key=lambda row: Decimal(row['total']), reverse=data['mode'] == 'exchange')
        return dict(context=dict(zip(CONTEXT, context)), rows=rows, truncated=len(observations) > LIMIT)
