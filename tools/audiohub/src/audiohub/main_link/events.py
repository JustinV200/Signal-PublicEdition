"""What `MainRelay.ask()` yields while main answers one spoken request.

The voice loop turns each ReplyText into a kernel message and uses TurnDone
to know the turn is over.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReplyText:
    """One sentence of main's reply, in the order main wrote it.

    Attributes:
        text: The sentence, exactly as main wrote it (not yet cleaned for speech).
    """

    text: str


@dataclass(frozen=True)
class TurnDone:
    """The end of one turn. Always the last event of an ask() call.

    Attributes:
        duration_s: How long the turn took, in seconds, from sending to its end.
        cost_usd: What the turn cost in US dollars, or None when it isn't known.
        is_error: True when the turn failed or never left main's queue. A turn
            the user stopped usually ends normally (main goes idle), so False.
    """

    duration_s: float
    cost_usd: float | None
    is_error: bool
