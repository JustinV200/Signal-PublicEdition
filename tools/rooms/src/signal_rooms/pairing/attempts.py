"""Guess accounting for one open code: its live sessions and its failed ones.

Part of pairing/. Each `pake1` reply hands out a confirm tag the asker can test one password
guess against, so a session that hasn't confirmed counts against the code. A new session needs
`failed + pending < MAX_FAILED`, and the code closes the moment `failed` reaches MAX_FAILED:
at most MAX_FAILED guesses per code, even with concurrent attackers. No locking here; the
host's lock covers it.
"""

from dataclasses import dataclass, field

from signal_rooms.pairing.keys import SessionKeys

MAX_FAILED = 3
SESSION_TTL_S = 60.0


@dataclass
class Session:
    """One joiner's run: its first message (for idempotent replays), keys and cached replies."""

    msg: bytes
    keys: SessionKeys = field(repr=False)
    started: float
    first_reply: bytes
    # The cached pake2 reply once the joiner confirmed; None while pending.
    sealed_reply: bytes | None = None


class CodeAttempts:
    """Sessions keyed by (joiner node id, session id), and the failed count."""

    def __init__(self) -> None:
        self.failed = 0
        self.sessions: dict[tuple[str, str], Session] = {}

    @property
    def pending(self) -> int:
        """Sessions started but not yet confirmed."""
        return sum(1 for s in self.sessions.values() if s.sealed_reply is None)

    @property
    def closed(self) -> bool:
        """True once the code has used up its guesses."""
        return self.failed >= MAX_FAILED

    def can_start(self) -> bool:
        """Whether another session may begin without risking a fourth guess."""
        return self.failed + self.pending < MAX_FAILED

    def fail(self, key: tuple[str, str]) -> None:
        """End a pending session as a failed guess."""
        self.sessions.pop(key, None)
        self.failed += 1

    def expire(self, now: float) -> None:
        """Drop sessions older than SESSION_TTL_S; unconfirmed ones count as failed."""
        for key, session in list(self.sessions.items()):
            if now - session.started < SESSION_TTL_S:
                continue
            if session.sealed_reply is None:
                self.failed += 1
            del self.sessions[key]
