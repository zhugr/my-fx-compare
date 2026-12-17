"""Persistent provider grants and atomic shared request budgets."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


GLOBAL_MINUTE_LIMIT = 12
GLOBAL_DAY_LIMIT = 100
COLLECTION = 'fx_public_v1'


class BudgetExceeded(Exception):
    def __init__(self, seconds):
        self.seconds = seconds


@dataclass(frozen=True)
class Grant:
    revision: str
    rights_ref: str
    valid_until: datetime
    scopes: frozenset[str]
    max_amount: Decimal
    per_minute: int
    per_day: int
    max_quote_age: int

    @classmethod
    def read(cls, data, request, now):
        if (not data or data.get('environment') != 'production'
                or data.get('enabled') is not True or data.get('public_display') is not True
                or data.get('comparison') is not True):
            return None
        try:
            revision, rights_ref = data['revision'], data['rights_ref']
            expires, scopes = data['valid_until'], data['scopes']
            amount = data['max_amount']
            max_amount = Decimal(amount) if isinstance(amount, str) else Decimal(0)
            caps = (data['per_minute'], data['per_day'], data['max_quote_age'])
            if (not all(isinstance(value, str) and value.strip() for value in (revision, rights_ref))
                    or not isinstance(expires, datetime) or expires.utcoffset() is None or expires <= now
                    or not isinstance(scopes, list) or not all(isinstance(scope, str) for scope in scopes)
                    or request.scope not in scopes or not max_amount.is_finite()
                    or not request.amount <= max_amount <= Decimal('100000')
                    or any(type(value) is not int or not 1 <= value <= ceiling
                           for value, ceiling in zip(caps, (GLOBAL_MINUTE_LIMIT, GLOBAL_DAY_LIMIT, 60)))):
                return None
        except (KeyError, ValueError, ArithmeticError):
            return None
        return cls(revision, rights_ref, expires, frozenset(scopes), max_amount, *caps)


def next_budget(previous, seconds, minute_limit, day_limit):
    result = {}
    waits = []
    for name, period, limit in (('minute', 60, minute_limit), ('day', 86400, day_limit)):
        bucket = seconds // period
        old_bucket = previous.get(f'{name}_window', -1)
        count = previous.get(f'{name}_count', 0)
        if type(old_bucket) is not int or old_bucket > bucket or type(count) is not int or count < 0:
            raise ValueError('Invalid stored request budget.')
        used = count if old_bucket == bucket else 0
        if used >= limit:
            waits.append(period - seconds % period)
        result.update({f'{name}_window': bucket, f'{name}_count': used + 1})
    if waits:
        raise BudgetExceeded(max(waits))
    return result


class FirestoreState:
    """Keep production grants and counters in a dedicated project/database."""

    def __init__(self, client, transactional):
        self.client = client
        self.transactional = transactional
        self.collection = client.collection(COLLECTION)

    @classmethod
    def connect(cls, project):
        from google.cloud import firestore

        return cls(firestore.Client(project=project), firestore.transactional)

    def _record(self, request):
        return self.collection.document(f'grant_{request.provider}_{request.product}')

    def reserve(self, request, now):
        approval = self._record(request)
        global_counter = self.collection.document('budget_global')
        provider_counter = self.collection.document(f'budget_{request.provider}')
        seconds = int(now.timestamp())

        @self.transactional
        def reserve(transaction):
            grant = Grant.read(approval.get(transaction=transaction, retry=None, timeout=3).to_dict(), request, now)
            if grant is None:
                return None
            total = global_counter.get(transaction=transaction, retry=None, timeout=3).to_dict() or {}
            specific = provider_counter.get(transaction=transaction, retry=None, timeout=3).to_dict() or {}
            total = next_budget(total, seconds, GLOBAL_MINUTE_LIMIT, GLOBAL_DAY_LIMIT)
            specific = next_budget(specific, seconds, grant.per_minute, grant.per_day)
            transaction.set(global_counter, total)
            transaction.set(provider_counter, specific)
            return grant

        return reserve(self.client.transaction(max_attempts=2))

    def authorized(self, request, grant, now):
        refreshed = self._record(request).get(retry=None, timeout=3).to_dict()
        return Grant.read(refreshed, request, now) == grant
