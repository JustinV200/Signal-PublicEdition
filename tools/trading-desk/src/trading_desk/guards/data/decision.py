"""What the order guards return: a Decision with structured reasons and limit trips.

The broker client sends the order only on ALLOW or CLIP (at the new size), logs every
Reason, and texts the owner once per LimitTrip (spec 7.17).
"""

from dataclasses import dataclass
from decimal import Decimal

ALLOW = "allow"
CLIP = "clip"
REJECT = "reject"


@dataclass(frozen=True)
class Reason:
    """Why an order was rejected or clipped.

    Attributes:
        rule: Short machine name of the rule (e.g. "pot_cap", "buying_power").
        message: One line the decider and the logs can read, with the numbers.
    """

    rule: str
    message: str


@dataclass(frozen=True)
class LimitTrip:
    """A hard limit (spec 7.17) that tripped: which limit, which book, the current numbers.

    Attributes:
        limit: Limit name, one of the constants in hard_limits.py.
        book: Book name.
        current: The measured value (loss or exposure in USD, or orders in the last hour).
        threshold: The limit it hit, in the same unit.
        message: One line for the owner's text.
    """

    limit: str
    book: str
    current: Decimal
    threshold: Decimal
    message: str


@dataclass(frozen=True)
class Decision:
    """What check_order decided.

    Attributes:
        action: ALLOW, CLIP or REJECT.
        new_size: On CLIP, the reduced size in the intent's own unit (qty or notional).
        reasons: Every rejection reason, or the clip reason.
        trips: Hard limits tripped, reported even when a closing order is allowed.
        halt_book: The drawdown limit tripped, so the caller must set the book's halted flag.
    """

    action: str
    new_size: Decimal | None = None
    reasons: tuple[Reason, ...] = ()
    trips: tuple[LimitTrip, ...] = ()
    halt_book: bool = False

    @property
    def is_sendable(self) -> bool:
        """True when the order may go to Alpaca (as is, or at new_size)."""
        return self.action != REJECT
