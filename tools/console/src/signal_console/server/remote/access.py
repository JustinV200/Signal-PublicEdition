"""What the phone door shares between its routes, the local `console phone` route and the door.

One PhoneAccess lives as long as the server: the door's own page sessions
(never the desktop's), the paired phones, the counters, and the config the
door is open with now (None while it's shut). It makes the links `console
phone pair|link` print and puts a feed note on every pairing, revoke and link.
"""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

from aiohttp import web

from signal_console.paths import PHONE_DEVICES_FILE
from signal_console.phone import (
    PAIR_KEY_TTL_S,
    Device,
    PhoneDevices,
    PhoneError,
    RemoteConfig,
    paired_note,
    preview_link_note,
    revoked_note,
    signed_in_note,
)
from signal_console.server.events import EventHub
from signal_console.server.remote.limits import (
    MAX_SENDS,
    SEND_WINDOW_S,
    FailureLock,
    SlidingWindow,
)
from signal_console.server.security import SessionAuth

# Phone logins never push out desktop windows: they have their own, smaller list.
MAX_PHONE_SESSIONS = 4
# A phone page session lasts at most this long ("tab-long"), and only in memory: a
# restart, a revoke or `console phone disable` ends it. The app signs in again with
# its device token (which does survive restarts); a browser preview needs a new link.
PHONE_SESSION_MAX_AGE_S = 12 * 3600.0
MAX_PHONE_STREAMS = 3
DOOR_OFF = "phone access is off; run console phone enable in your own terminal first"


class PhoneAccess:
    """The phone door's sessions, paired phones, limits and current config."""

    def __init__(
        self,
        events: EventHub,
        state_dir: Path,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Wire the paired phones' file in `state_dir`; phone page sessions live in memory only.

        Args:
            events: Where the feed notes go.
            state_dir: The console's .state folder.
            clock: Epoch seconds, for device times and notes (tests pass a fake).
            monotonic: Seconds for the session age, pairing keys, the lockout and the send cap, so
                a wall-clock change can't stretch or end them (tests pass a fake).
        """
        self._events = events
        self._clock = clock
        self.sessions = SessionAuth(
            clock=monotonic, max_sessions=MAX_PHONE_SESSIONS, max_age_s=PHONE_SESSION_MAX_AGE_S
        )
        self.devices = PhoneDevices(state_dir / PHONE_DEVICES_FILE, clock, monotonic)
        self.lock = FailureLock(monotonic)
        self.sends = SlidingWindow(MAX_SENDS, SEND_WINDOW_S, monotonic)
        # The handler tasks of the open phone event streams, so a revoke can end them.
        self.streams: set[asyncio.Task[object]] = set()
        self.config: RemoteConfig | None = None

    def pair_link(self, label: str) -> str:
        """`https://<host>:8443/#pair=<key>`: a one-time, 10-minute pairing link for the app.

        Raises:
            PhoneError: The door is shut, the label is bad or taken, or 2 phones are paired.
        """
        config = self._open_config()
        return config.link(f"pair={self.devices.issue_pair_key(label)}")

    def preview_link(self) -> str:
        """`https://<host>:8443/#k=<key>`: opens the phone page in a browser, once, within 10 min.

        Raises:
            PhoneError: The door is shut.
        """
        config = self._open_config()
        key = self.sessions.issue_login_key(ttl_s=PAIR_KEY_TTL_S)
        self.note(preview_link_note())
        return config.link(f"k={key}")

    def revoke(self, label: str | None) -> list[str]:
        """Unpair one phone (by label) or all (None), and sign out every phone page.

        Returns:
            The labels unpaired. Phone pages are signed out even when none matched.

        Raises:
            DevicesFileError: The paired phones' file can't be read or written; the
                pages are still signed out.
        """
        try:
            labels = self.devices.revoke(label)
        finally:
            # A revoke must end the pages even when the file can't be touched.
            self.sign_out_pages()
        if labels or label is None:
            self.note(revoked_note(labels, is_all=label is None))
        return labels

    def sign_out_pages(self) -> None:
        """End every phone page session and unused pairing key, and cut every open stream now."""
        self.sessions.forget_all()
        self.devices.drop_pair_keys()
        for stream in list(self.streams):
            stream.cancel()

    def paired(self, device: Device) -> None:
        """Note a new pairing in the feed."""
        self.note(paired_note(device.label))

    def signed_in(self, device: Device, is_first_today: bool) -> None:
        """Note a phone's first sign-in of the day in the feed."""
        if is_first_today:
            self.note(signed_in_note(device, self._clock()))

    def note(self, text: str) -> None:
        """Put `text` in the console's feed as a note (kept in the history)."""
        self._events.note(text)

    def _open_config(self) -> RemoteConfig:
        if self.config is None:
            raise PhoneError(DOOR_OFF)
        return self.config


PHONE_KEY = web.AppKey("phone", PhoneAccess)
