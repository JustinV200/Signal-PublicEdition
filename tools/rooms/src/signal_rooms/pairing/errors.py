"""PairingError: why a join-code step failed, as a reason the UI can switch on plus words.

Part of pairing/. Every other pairing module raises this, so U13b maps `reason` to text.
"""

# format: the typed code isn't a code. unreachable: nobody answered. wrong_code: the secret part
# is wrong. refused: the host said no (or a frame was malformed). bad_payload: the offer failed
# its checks.
REASONS = ("format", "unreachable", "wrong_code", "refused", "bad_payload")


class PairingError(Exception):
    """A pairing step failed.

    Attributes:
        reason: One of REASONS.
        words: A sentence for the person (may be empty; the host's words on "refused").
    """

    def __init__(self, reason: str, words: str = "") -> None:
        assert reason in REASONS, reason
        super().__init__(words or reason)
        self.reason = reason
        self.words = words
