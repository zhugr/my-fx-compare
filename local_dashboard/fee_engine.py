"""Versioned fee disclosures and decimal calculation for a known fee."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


WALLET = 'wallet'
CARD = 'card_purchase'
TRANSFER = 'bank_transfer'


@dataclass(frozen=True)
class FeePolicy:
    product: str
    method: str
    effective_on: date
    verified_through: date
    source_url: str
    percent: Decimal
    expires_on: date | None = None

    def applies(self, method, day):
        return (
            self.method == method and self.effective_on <= day <= self.verified_through
            and (self.expires_on is None or day <= self.expires_on)
        )


def fee_adjusted_amount(mode, amount, *, percent=Decimal(0), fixed=Decimal(0)):
    """Apply a separately known fee in the result currency, without rounding."""
    if mode not in ('exchange', 'spending'):
        raise ValueError('Unknown conversion mode.')
    if any(not value.is_finite() for value in (amount, percent, fixed)):
        raise ValueError('Amounts must be finite.')
    if amount <= 0 or not 0 <= percent < 100 or fixed < 0:
        raise ValueError('Invalid amount or fee.')
    fee = amount * percent / 100 + fixed
    total = amount + fee if mode == 'spending' else amount - fee
    if total <= 0:
        raise ValueError('Fees must leave a positive amount.')
    return total
