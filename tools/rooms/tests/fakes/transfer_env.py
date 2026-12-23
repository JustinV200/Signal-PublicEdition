"""Test kit for file transfer: a room with a FileSync, helpers to post and place versions, and a
fake engine and link so the runner and fetcher run without a network."""

import base64
import hashlib
import itertools
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fakes.files_room import make_sync

from signal_rooms.files import (
    FILE_VERSION,
    FileVersion,
    parse_version,
    tombstone_fields,
    version_fields,
)
from signal_rooms.files.transfer.place import place_version
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync import Peer, PeerKind
from signal_rooms.wire import encode_reply, loads_strict


def sha_of(data: bytes) -> str:
    """The sha256 hex of `data`."""
    return hashlib.sha256(data).hexdigest()


def edit_after(monkeypatch, owner: Any, name: str, path: Path, data: bytes) -> None:
    """Make the next call of `owner.name` write `data` to `path` just after it returns, as a
    program editing the file at that moment would."""
    real = getattr(owner, name)

    def call_then_edit(*args: Any) -> Any:
        monkeypatch.setattr(owner, name, real)  # once: saving the record also replaces a file
        result = real(*args)
        path.write_bytes(data)
        return result

    monkeypatch.setattr(owner, name, call_then_edit)


class Env:
    """One room: its FileSync, content, folder, and helpers to post, place and delete files."""

    def __init__(self, tmp_path: Path) -> None:
        self.sync, self.content, self.folder = make_sync(tmp_path)
        self.tmp = tmp_path
        self.room_id = self.sync.room_id
        self._counter = itertools.count()

    def post(self, path: str, data: bytes, base: tuple[str, ...] = (), exec_flag=False, size=None):
        """Post a version of `path` as another member would; returns the FileVersion."""
        fields = version_fields(
            path, (sha_of(data), len(data) if size is None else size, exec_flag), list(base)
        )
        return parse_version(self.content.post(self.room_id, FILE_VERSION, fields), fields)

    def tombstone(self, path: str, base: tuple[str, ...]) -> FileVersion:
        """Post a delete of `path`."""
        fields = tombstone_fields(path, list(base))
        return parse_version(self.content.post(self.room_id, FILE_VERSION, fields), fields)

    def part(self, data: bytes) -> Path:
        """A part file holding `data`, outside the room folder."""
        path = self.tmp / f"part{next(self._counter)}.bin"
        path.write_bytes(data)
        return path

    def put(self, path: str, data: bytes, base: tuple[str, ...] = (), exec_flag=False):
        """Post a version and place it (a file we hold as synced); returns the FileVersion."""
        version = self.post(path, data, base, exec_flag)
        place_version(self.sync, self.content, version, self.part(data))
        return version


class FakeLink:
    """A msg link whose `send` is answered by a per-node function of the request body."""

    def __init__(self, behaviours: dict[str, Any]) -> None:
        self.behaviours = behaviours
        self.sent: list[tuple[str, dict]] = []

    def send(self, node: str, frame: bytes, timeout_ms: int = 0, **_: Any) -> dict:
        if node not in self.behaviours:
            raise SidecarError("no such node", 502)
        body = loads_strict(frame)["b"]
        self.sent.append((node, body))
        return {"frame": self.behaviours[node](body)}


def serving(data: bytes, honest: bool = True):
    """A behaviour that serves `data`; wrong bytes if not honest."""

    def behave(body: dict) -> bytes:
        chunk = data[body["offset"] : body["offset"] + body["length"]]
        chunk = chunk if honest else bytes(b ^ 0xFF for b in chunk)
        reply = {
            "sha256": body["sha256"],
            "offset": body["offset"],
            "data": base64.b64encode(chunk).decode(),
        }
        return encode_reply("chunk", reply)

    return behave


class RecordingGuard:
    """Stands in for PeerGuard: remembers who was offended."""

    def __init__(self) -> None:
        self.offenses: list[str] = []

    def offense(self, who: str) -> None:
        self.offenses.append(who)

    def is_blocked(self, who: str) -> bool:
        return False


def member(name: str) -> Peer:
    """A member peer whose node and key are made from `name`."""
    return Peer(name * 8, name * 16, PeerKind.MEMBER)


def fake_engine(env: Env, peers: list[Peer], link: FakeLink, guard=None) -> SimpleNamespace:
    """Just enough SyncEngine for pick_sources and the runner."""
    room = SimpleNamespace(room_id=env.room_id, mode_of=lambda key: "full_trust")
    return SimpleNamespace(
        rooms=SimpleNamespace(get=lambda room_id: room, all=lambda dms=False: [room]),
        targets=lambda _room: peers,
        ticker=SimpleNamespace(links={p.node for p in peers}, is_offline=lambda node: False),
        content=env.content,
        guard=guard or RecordingGuard(),
        link=lambda: link,
    )
