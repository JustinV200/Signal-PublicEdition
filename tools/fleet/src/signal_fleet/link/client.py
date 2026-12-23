"""The old PC's `Peer`: the move's calls as requests to the new PC's door."""

import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from signal_fleet.errors import PeerRefused
from signal_fleet.link import uploads
from signal_fleet.link.connection import TIMEOUT_S, Call, Connection
from signal_fleet.link.wire import encode
from signal_fleet.move import Departure, Entry, Listing, OldInfo

# For requests that work long on the new PC, or wait there for a person (the vault).
LONG_TIMEOUT_S = 900


class Outbox(Protocol):
    """Where the old PC takes what it sends from."""

    def source_path(self, entry: Entry) -> Path: ...
    def bundle_path(self, n: int) -> Path:
        """The git bundle of the listing's n-th repository."""

    def rooms_secret(self) -> bytes | None:
        """rooms' sealed things as JSON, or None with no identity. Held in memory only."""

    def accounts_secret(self) -> bytes | None:
        """The job-site logins as JSON, or None when there are none to import."""


class Client:
    """`signal_fleet.move.Peer` over a `Connection`."""

    def __init__(self, connection: Connection, outbox: Outbox) -> None:
        self._connection, self._outbox = connection, outbox

    def start(self, departure: Departure, info: OldInfo) -> str:
        body = {
            "migration": departure.migration,
            "has_identity": departure.has_identity,
            "info": encode(info),
            "tools_on": list(departure.was_on.tools_on()),
        }
        return self._post("/v1/start", body, "phase", str, LONG_TIMEOUT_S)

    def send_listing(self, listing: Listing) -> list[str]:
        return self._post("/v1/listing", encode(listing), "missing", list)

    def send_files(self, listing: Listing, keys: list[str]) -> list[str]:
        wanted = set(keys)
        damaged = []
        for batch in uploads.batches([e for e in listing.entries if e.key in wanted]):
            answer = self._connection.send(self._files_call(batch))
            damaged += answer.get("bad", [])
        for n in range(len(listing.repos)):
            if not self._send_bundle(n):
                damaged.append(f"bundle:{n}")
        return damaged

    def _files_call(self, batch: list[Entry]) -> Call:
        def body() -> Iterable[bytes]:
            for entry in batch:
                path = self._outbox.source_path(entry)
                yield from uploads.framed(entry.key, path, entry.size, entry.mtime_ns)

        length = uploads.framed_length([entry.size for entry in batch])
        return Call("/v1/files", body, length, {"X-Fleet-Count": str(len(batch))})

    def _send_bundle(self, n: int) -> bool:
        path = self._outbox.bundle_path(n)
        size = path.stat().st_size
        key = Entry("bundle", str(n), size, 0, False).key
        call = Call(
            "/v1/bundle",
            lambda: uploads.framed(key, path, size),
            uploads.framed_length([size]),
            {"X-Fleet-Repo": str(n)},
        )
        return self._connection.send(call).get("stored") is True

    def send_secrets(self) -> None:
        for path, read, timeout_s in (
            ("/v1/secret/rooms", self._outbox.rooms_secret, None),
            ("/v1/secret/accounts", self._outbox.accounts_secret, LONG_TIMEOUT_S),
        ):
            payload = read()
            if payload is None:
                continue
            call = _call(path, payload)
            self._connection.send(replace(call, timeout_s=timeout_s) if timeout_s else call)

    def ready(self, digest: str) -> list[str]:
        return self._post("/v1/ready", {"digest": digest}, "problems", list, LONG_TIMEOUT_S)

    def release(self, migration: str) -> None:
        self._connection.send(_call("/v1/release", json.dumps({"migration": migration}).encode()))

    def cancel(self, migration: str) -> bool:
        body = {"migration": migration}
        return self._post("/v1/cancel", body, "dropped", bool, LONG_TIMEOUT_S)

    def _post(self, path: str, body: dict, field: str, shape: type, timeout_s: float = TIMEOUT_S):
        """Send `body` as JSON and return the answer's `field`."""
        call = replace(_call(path, json.dumps(body).encode()), timeout_s=timeout_s)
        answer = self._connection.send(call)
        value = answer.get(field)
        if not isinstance(value, shape):
            raise PeerRefused(f"the new PC's answer to {path} can't be read")
        return value


def _call(path: str, data: bytes) -> Call:
    body: Callable[[], bytes] = lambda: data  # noqa: E731
    return Call(path, body, len(data))
