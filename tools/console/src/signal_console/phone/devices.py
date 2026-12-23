"""Paired phones: one-time pairing keys, and device tokens kept as digests in remote-devices.json.

`console phone pair` gets a pairing key (single use, PAIR_KEY_TTL_S) from the
running server; the phone trades it once for a device token, which it keeps
and the PC never stores: the file holds the token's SHA-256 digest, a label
and the paired and last-used times. A token unused for IDLE_EXPIRY_S stops
working, at most MAX_DEVICES phones are paired at once, and a revoke drops one
or all. The file is re-read on every call, so `console phone revoke` with the
server down and the running server never overwrite each other's changes.
Pairing keys live in memory only (a restart forgets them).

A misread must never unpair a phone: the file is replaced atomically (a
reader never sees half of it), a sign-in rewrites it only on a phone's first
use of the day, and a file that exists but can't be read or parsed raises
DevicesFileError instead of reading as "no phones" (which the app would take
as "unpaired" and forget its token).
"""

import hashlib
import hmac
import secrets
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from signal_console.phone.devices_file import Device, PhoneError, load_devices, save_devices

PAIR_KEY_TTL_S = 10 * 60.0
IDLE_EXPIRY_S = 30 * 24 * 3600.0
MAX_DEVICES = 2
MAX_LABEL_CHARS = 40
TOKEN_BYTES = 32


def token_digest(token: str) -> str:
    """A device token's SHA-256 hex digest (surrogatepass: a junk header hashes, never raises).

    The same as server/security/token_digests.py's: this package sits below the
    server (the doctor reads it), so importing the server's copy would be circular.
    """
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def clean_label(label: str) -> str:
    """The label trimmed, or PhoneError when it's blank, too long or holds control characters."""
    label = label.strip()
    if not label or len(label) > MAX_LABEL_CHARS or not label.isprintable():
        raise PhoneError(f"the label must be 1 to {MAX_LABEL_CHARS} printable characters")
    return label


class PhoneDevices:
    """The paired phones on disk and the pairing keys in memory.

    Every method but drop_pair_keys raises DevicesFileError when the file exists
    but can't be read (and pair, use and revoke when it can't be written).
    """

    def __init__(
        self,
        path: Path,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Wire the store.

        Args:
            path: remote-devices.json (need not exist yet).
            clock: Epoch seconds, for the times saved in the file (tests pass a fake).
            monotonic: Seconds for the in-memory pairing keys' expiry, so a wall-clock
                change can't stretch or end them (tests pass a fake).
        """
        self._path = path
        self._clock = clock
        self._monotonic = monotonic
        # key -> (label, expires at in monotonic seconds)
        self._pending: dict[str, tuple[str, float]] = {}

    def devices(self) -> list[Device]:
        """The paired phones still in use, oldest first; never writes the file."""
        return self._live()

    def issue_pair_key(self, label: str) -> str:
        """A one-time pairing key for a phone called `label`, valid PAIR_KEY_TTL_S.

        Raises:
            PhoneError: A bad or taken label, or MAX_DEVICES phones are paired already.
        """
        label = clean_label(label)
        devices = self._live()
        if len(devices) >= MAX_DEVICES:
            raise PhoneError(
                f"{MAX_DEVICES} phones are paired already; revoke one first (console phone revoke)"
            )
        if any(device.label.casefold() == label.casefold() for device in devices):
            raise PhoneError(f'a phone called "{label}" is paired already; pick another --label')
        now = self._monotonic()
        self._drop_expired_keys(now)
        key = secrets.token_urlsafe(TOKEN_BYTES)
        self._pending[key] = (label, now + PAIR_KEY_TTL_S)
        return key

    def pair(self, supplied_key: str) -> tuple[str, Device] | None:
        """Use up a pairing key: a new device token and its record, or None for a bad key.

        The phone limit and the label are checked again, since several keys can be
        issued before any is used.
        """
        self._drop_expired_keys(self._monotonic())
        # Compare against every live key in constant time; there are only a few.
        matches = [key for key in self._pending if _same(supplied_key, key)]
        if not matches:
            return None
        # Read the file before spending the key, so an unreadable file leaves the link usable.
        devices = self._live()
        label, _ = self._pending.pop(matches[0])
        # Both checks again: two keys can be issued (one per label) before either is used.
        is_taken = any(device.label.casefold() == label.casefold() for device in devices)
        if len(devices) >= MAX_DEVICES or is_taken:
            return None
        token = secrets.token_urlsafe(TOKEN_BYTES)
        now = self._clock()
        device = Device(label, token_digest(token), now, now)
        save_devices(self._path, [*devices, device])
        return token, device

    def use(self, supplied_token: str) -> tuple[Device, bool] | None:
        """Check a device token and note its use.

        Returns:
            The device as it was before this use, and whether this is its first
            use on this local day (for the feed note); None for an unknown or idle token.

        Raises:
            DevicesFileError: The file can't be read (never None for that: None unpairs the app).
        """
        supplied = token_digest(supplied_token)
        devices = self._live()
        # Check every digest, so the time taken doesn't say which one matched.
        found = [device for device in devices if _same(supplied, device.digest)]
        if not found:
            return None
        now = self._clock()
        device = found[0]
        is_first_today = _local_day(device.last_used_at) != _local_day(now)
        # Once a day is enough for the 30-day idle expiry, and each write risks the file.
        if is_first_today:
            used = Device(device.label, device.digest, device.paired_at, now)
            save_devices(self._path, [used if item is device else item for item in devices])
        return device, is_first_today

    def revoke(self, label: str | None) -> list[str]:
        """Unpair the phone called `label` (case-insensitive), or every phone for None.

        Returns:
            The labels removed ([] when none matched). Unused pairing keys for
            the label (every key, for None) are dropped too, so a revoke can't be
            undone by a key already handed out.
        """
        devices = self._live()
        if label is None:
            self.drop_pair_keys()
            gone = devices
        else:
            self._pending = {
                key: pending
                for key, pending in self._pending.items()
                if pending[0].casefold() != label.casefold()
            }
            gone = [device for device in devices if device.label.casefold() == label.casefold()]
        if gone:
            save_devices(self._path, [device for device in devices if device not in gone])
        return [device.label for device in gone]

    def drop_pair_keys(self) -> None:
        """Forget every unused pairing key (phone access shutting, or every page signed out)."""
        self._pending.clear()

    def _live(self) -> list[Device]:
        devices = load_devices(self._path)
        cutoff = self._clock() - IDLE_EXPIRY_S
        # Read-only (the doctor calls it): idle phones leave the file at the next change.
        return [device for device in devices if device.last_used_at > cutoff]

    def _drop_expired_keys(self, now: float) -> None:
        for key in [key for key, (_, expiry) in self._pending.items() if expiry <= now]:
            del self._pending[key]


def _same(supplied: str, expected: str) -> bool:
    # server/security's secrets_match; copied because this package sits below the server.
    return hmac.compare_digest(
        supplied.encode("utf-8", "surrogatepass"), expected.encode("utf-8", "surrogatepass")
    )


def _local_day(epoch_s: float) -> str:
    return datetime.fromtimestamp(epoch_s).astimezone().date().isoformat()
