"""Exact money helpers shared by the guards (config percents are floats, money is Decimal)."""

from decimal import Decimal

ONE_HUNDRED = Decimal(100)


def percent_of(amount: Decimal, percent: float) -> Decimal:
    """percent (0-100) of amount, exact: the float goes through str, so 0.1 stays 0.1."""
    return amount * Decimal(str(percent)) / ONE_HUNDRED
