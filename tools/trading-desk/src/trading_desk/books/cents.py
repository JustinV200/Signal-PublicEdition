"""Exact conversion between Decimal dollars and desk.db's INTEGER cents columns."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
CENT_EXPONENT = -2


def to_cents(amount: Decimal) -> int:
    """amount in whole cents (half a cent rounds up), for a *_cents column."""
    return int(amount.quantize(CENT, rounding=ROUND_HALF_UP).scaleb(-CENT_EXPONENT))


def from_cents(cents: int) -> Decimal:
    """A *_cents value back to exact dollars."""
    return Decimal(cents).scaleb(CENT_EXPONENT)
