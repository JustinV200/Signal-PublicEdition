"""What each request of the old PC does on the new one, once the door has let it in."""

import errno
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import BinaryIO, Protocol

from signal_fleet.errors import OutOfSpace, Refused
from signal_fleet.link.wire import decode
from signal_fleet.move import Arriving, Entry, Listing, OldInfo

MAX_JSON = 1 << 20
MAX_LISTING = 256 << 20
MAX_FILES = 256
KEY_BYTES = 32
HASH_BYTES = 32
ERROR_DISK_FULL = 112  # Windows' code; Linux says ENOSPC


class Inbox(Protocol):
    """Where the new PC puts what arrives: payload's staging and the secret importers."""

    def store(self, entry: Entry, body: BinaryIO) -> bool:
        """`body` holds the file's `entry.size` bytes, then their SHA-256. False: damaged."""

    def store_bundle(self, n: int, body: BinaryIO, size: int) -> bool:
        """The same for the bundle of the listing's n-th repository."""

    def receive_rooms(self, payload: bytes) -> None: ...
    def receive_accounts(self, payload: bytes) -> None: ...


class Part:
    """The next `size` bytes of a request's body, and no more."""

    def __init__(self, stream: BinaryIO, size: int) -> None:
        self._stream, self.left = stream, size

    def read(self, count: int = -1) -> bytes:
        count = self.left if count < 0 else min(count, self.left)
        data = self._stream.read(count) if count else b""
        self.left -= len(data)
        return data

    def drain(self) -> None:
        """Read what nobody took, so that the answer reaches the sender."""
        while self.read(1 << 16):
            pass


@dataclass(frozen=True)
class Request:
    """A request's body and headers, as far as a route needs them."""

    body: Part
    headers: dict[str, str]


class Routes:
    """One method per route. They answer with JSON-ready data."""

    def __init__(self, arriving: Arriving, inbox: Inbox) -> None:
        self._arriving, self._inbox = arriving, inbox
        # The hash of the logins last finished with, so that the vault asks once per run.
        self._accounts_done: bytes | None = None
        self.handlers: dict[str, Callable[[Request], dict]] = {
            "/v1/start": self._start,
            "/v1/listing": self._listing,
            "/v1/files": self._files,
            "/v1/bundle": self._bundle,
            "/v1/secret/rooms": self._rooms,
            "/v1/secret/accounts": self._accounts,
            "/v1/ready": self._ready,
            "/v1/release": self._release,
            "/v1/cancel": self._cancel,
        }

    def _start(self, request: Request) -> dict:
        body = _fields(request, migration=str, has_identity=bool, info=dict, tools_on=list)
        info = decode(OldInfo, body["info"])
        # The migration id becomes a folder's and a git ref's name.
        if not body["migration"].isalnum():
            raise Refused("that isn't a migration id")
        tools_on = decode(tuple[str, ...], body["tools_on"])
        phase = self._arriving.start(body["migration"], info, body["has_identity"], tools_on)
        return {"phase": phase}

    def _listing(self, request: Request) -> dict:
        return {"missing": self._arriving.listing(decode(Listing, _json(request)))}

    def _current_listing(self) -> Listing:
        self._arriving.require_staging()
        listing = self._arriving.listing_now
        if listing is None:
            raise Refused("send the list of files first")
        return listing

    def _files(self, request: Request) -> dict:
        entries = {entry.key: entry for entry in self._current_listing().entries}
        count = _number(request, "x-fleet-count")
        if not 0 < count <= MAX_FILES:
            raise Refused("too many files in one request")
        answer = {"stored": [], "bad": []}
        for _ in range(count):
            key = request.body.read(KEY_BYTES).hex()
            entry = entries.get(key)
            if entry is None:
                raise Refused("a file that isn't on the list")
            part = Part(request.body, entry.size + HASH_BYTES)
            stored = _writing(lambda entry=entry, part=part: self._inbox.store(entry, part))
            answer["stored" if stored else "bad"].append(key)
            part.drain()
        return answer

    def _bundle(self, request: Request) -> dict:
        repos = len(self._current_listing().repos)
        number = _number(request, "x-fleet-repo")
        size = request.body.left - KEY_BYTES - HASH_BYTES
        if not (0 <= number < repos and size >= 0):
            raise Refused("that bundle isn't on the list")
        request.body.read(KEY_BYTES)
        part = Part(request.body, size + HASH_BYTES)
        stored = _writing(lambda: self._inbox.store_bundle(number, part, size))
        return {"stored": stored}

    def _rooms(self, request: Request) -> dict:
        self._arriving.require_staging()
        payload = request.body.read()
        _writing(lambda: self._inbox.receive_rooms(payload))
        return {}

    def _accounts(self, request: Request) -> dict:
        self._arriving.require_staging()
        payload = request.body.read()
        digest = hashlib.sha256(payload).digest()
        if digest != self._accounts_done:
            _writing(lambda: self._inbox.receive_accounts(payload))
            self._accounts_done = digest  # only the hash is kept, and only after success
        return {}

    def _ready(self, request: Request) -> dict:
        digest = _fields(request, digest=str)["digest"]
        return {"problems": _writing(lambda: self._arriving.ready(digest))}

    def _release(self, request: Request) -> dict:
        self._arriving.release(_fields(request, migration=str)["migration"])
        return {}

    def _cancel(self, request: Request) -> dict:
        return {"dropped": self._arriving.cancel(_fields(request, migration=str)["migration"])}


def _writing(work: Callable):
    """Run `work`, turning a full disk into OutOfSpace."""
    try:
        return work()
    except OSError as error:
        if error.errno == errno.ENOSPC or getattr(error, "winerror", None) == ERROR_DISK_FULL:
            raise OutOfSpace("the new PC's disk is full: free some space and run again") from None
        raise


def _json(request: Request):
    try:
        return json.loads(request.body.read())
    except ValueError:
        raise Refused("that isn't JSON") from None


def _fields(request: Request, **shapes: type) -> dict:
    """The request's JSON object, with exactly these fields of these types."""
    body = _json(request)
    if not isinstance(body, dict) or set(body) != set(shapes):
        raise Refused("that request has the wrong fields")
    if any(type(body[name]) is not shape for name, shape in shapes.items()):
        raise Refused("that request has the wrong fields")
    return body


def _number(request: Request, header: str) -> int:
    value = request.headers.get(header, "")
    if not value.isdecimal():
        raise Refused(f"{header} is missing")
    return int(value)
