"""Strict, provenance-aware internal FX quote model."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re

class FxError(Exception):
    """Safe-to-display API or validation error (no request headers or secrets)."""

class FxTransportError(FxError):
    pass

class FxBusinessError(FxError):
    pass

class FxSchemaError(FxError):
    pass

ISO_ALPHA = re.compile(r"^[A-Z]{3}$")

@dataclass(frozen=True)
class FxRequest:
    source: str
    target: str
    amount: Decimal
    requested_date: str | None = None

    def __post_init__(self):
        if not ISO_ALPHA.fullmatch(self.source) or not ISO_ALPHA.fullmatch(self.target):
            raise FxError("Currency must be an ISO 4217 alpha-3 code, e.g. JPY or MYR")
        if self.source == self.target:
            raise FxError("Use different currencies for an API conversion test")
        if not self.amount.is_finite() or self.amount <= 0:
            raise FxError("Amount must be a positive finite number")
        if self.requested_date:
            try:
                d = date.fromisoformat(self.requested_date)
                if d.isoformat() != self.requested_date:
                    raise ValueError()
            except ValueError:
                raise FxError("Date must be YYYY-MM-DD") from None

def money(value, name: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise FxSchemaError(f"Missing or invalid {name}")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise FxSchemaError(f"Missing or invalid {name}") from None
    if not result.is_finite() or result <= 0:
        raise FxSchemaError(f"Invalid {name}: expected positive finite number")
    return result

@dataclass(frozen=True)
class FxQuote:
    provider: str
    environment: str
    product: str
    source: str
    target: str
    source_amount: Decimal
    target_amount: Decimal
    rate: Decimal  # target per ONE source; not necessarily market mid-rate
    rate_date: str | None
    requested_date: str | None
    fee_note: str

    def __post_init__(self):
        if self.environment != "sandbox":
            raise FxSchemaError("This package supports sandbox only")
        if self.rate <= 0 or self.source_amount <= 0 or self.target_amount <= 0:
            raise FxSchemaError("Invalid normalized positive amounts")

    def summary(self) -> dict:
        return {
            "provider": self.provider,
            "environment": "SANDBOX - TEST DATA ONLY",
            "product": self.product,
            "source": self.source,
            "target": self.target,
            "source_amount": str(self.source_amount),
            "target_amount": str(self.target_amount),
            "rate_target_per_source": str(self.rate),
            "rate_date": self.rate_date or "not reported",
            "requested_date": self.requested_date or "not specified",
            "fee_note": self.fee_note,
            "publishable": False,
        }
