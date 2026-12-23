"""Page login: one-time keys from `console open`, traded for a session token the page sends back.

`console open` asks the server (with the local key) for a login key and opens
the page at /#k=<key>. The fragment never reaches a server or a Referer. The
page POSTs it to /api/login once; a key works one time, within
LOGIN_KEY_TTL_S. Each login mints a new random session token, which the page
holds and sends as the X-Console-Token header on every /api call.

A header, not a cookie: browsers send a 127.0.0.1 cookie to every port on
127.0.0.1, so any local listener would receive it. A header only goes where the
page's own script sends it. The server keeps SHA-256 digests of the newest
MAX_SESSIONS tokens, never the tokens. With a digest file (the real server) they
are saved on each login and loaded when SessionAuth is built, before the port
opens, so an open page keeps working across a restart and never sees a 401 while
the server starts.
"""

import hmac
import logging
import math
import secrets
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from signal_console.server.security.token_digests import load_digests, save_digests, token_digest

log = logging.getLogger(__name__)

SESSION_TOKEN_HEADER = "X-Console-Token"
LOGIN_KEY_TTL_S = 60.0
LOGIN_KEY_BYTES = 32
SESSION_TOKEN_BYTES = 32
# A few open windows at once; logging in past this forgets the oldest token.
MAX_SESSIONS = 8


def secrets_match(supplied: str, expected: str) -> bool:
    """Compare a supplied secret with the real one in constant time.

    Header values that weren't valid UTF-8 arrive holding lone surrogates;
    surrogatepass encodes those too, so they just fail to match instead of raising.
    """
    return hmac.compare_digest(
        supplied.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass")
    )


class SessionAuth:
    """Issues and redeems login keys, and checks page session tokens."""

    def __init__(
        self,
        digest_file: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        *,
        max_sessions: int = MAX_SESSIONS,
        max_age_s: float | None = None,
    ) -> None:
        """Start with no keys, and the sessions saved in `digest_file` (if any).

        Args:
            digest_file: Where the token digests are saved; None keeps them in memory only.
            clock: Monotonic seconds, for key expiry (tests pass a fake).
            max_sessions: How many sessions are kept; the phone door keeps fewer.
            max_age_s: A session ends this long after its login (the phone door's);
                None keeps it until it's pushed out or forgotten.
        """
        self._clock = clock
        self._digest_file = digest_file
        self._expiry_by_key: dict[str, float] = {}
        saved = load_digests(digest_file) if digest_file is not None else []
        # deque(maxlen) drops the oldest digest when a new one goes in past the cap.
        self._digests: deque[str] = deque(saved, maxlen=max_sessions)
        self._max_age_s = max_age_s
        # When each session logged in (clock seconds); a loaded one counts from now.
        self._started_at = dict.fromkeys(saved, clock())

    def issue_login_key(self, ttl_s: float = LOGIN_KEY_TTL_S) -> str:
        """A new single-use login key, valid for `ttl_s` (the phone's preview link lasts longer)."""
        self._drop_expired()
        key = secrets.token_urlsafe(LOGIN_KEY_BYTES)
        self._expiry_by_key[key] = self._clock() + ttl_s
        return key

    def forget_all(self) -> None:
        """End every session and drop every unused key (a phone revoke)."""
        self._expiry_by_key.clear()
        self._digests.clear()
        self._started_at.clear()
        self._save_digests()

    def log_in(self, supplied_key: str) -> str | None:
        """Use up a login key and start a page session.

        Returns:
            A new session token if the key was issued, unused and unexpired, else None.
        """
        if not self._redeem(supplied_key):
            return None
        token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
        digest = token_digest(token)
        self._digests.append(digest)
        self._started_at[digest] = self._clock()
        # Drop the start times of sessions the cap just pushed out.
        self._started_at = {kept: self._started_at[kept] for kept in self._digests}
        self._save_digests()
        return token

    def is_session_token(self, supplied: str) -> bool:
        """True if `supplied` is a live session token (and, with a max age, a young enough one)."""
        return self.seconds_left(supplied) is not None

    def seconds_left(self, supplied: str) -> float | None:
        """Clock seconds before the live session `supplied` reaches its max age.

        Returns:
            math.inf without a max age; None when `supplied` isn't a live session.
        """
        supplied_digest = token_digest(supplied)
        # Check every digest, so the time taken doesn't say which one matched.
        matched = [digest for digest in self._digests if secrets_match(supplied_digest, digest)]
        if not matched:
            return None
        if self._max_age_s is None:
            return math.inf
        left = self._started_at.get(matched[0], 0.0) + self._max_age_s - self._clock()
        return left if left > 0 else None

    def _save_digests(self) -> None:
        if self._digest_file is None:
            return
        # Runs in the event loop: two icacls runs per login (one per `console open`), cheap enough.
        try:
            save_digests(self._digest_file, list(self._digests))
        except OSError:
            # The new window still works; it just won't survive the next restart.
            log.warning("couldn't save session digests to %s", self._digest_file, exc_info=True)

    def _redeem(self, supplied: str) -> bool:
        self._drop_expired()
        # Compare against every live key in constant time; there are only a few.
        matches = [key for key in self._expiry_by_key if secrets_match(supplied, key)]
        for key in matches:
            del self._expiry_by_key[key]
        return bool(matches)

    def _drop_expired(self) -> None:
        now = self._clock()
        for key in [key for key, expiry in self._expiry_by_key.items() if expiry <= now]:
            del self._expiry_by_key[key]
