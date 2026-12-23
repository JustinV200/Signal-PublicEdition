"""What the guarded client refuses: one table of calls that must never reach the daemon."""

import contextlib
from pathlib import Path

import pytest

import signal_console
from signal_console.rooms.errors import RoomsError
from signal_console.rooms.power import GuardedClient
from signal_console.rooms.power.paths import PATHS

ROOM = "ab" * 32


class Daemon:
    """Stands in for the raw client; `sent` is every (call, path, body) it got."""

    folder = Path("unused")

    def __init__(self, saved=(), preview=None) -> None:
        self.sent: list = []
        self.saved = list(saved)
        self.preview = preview

    async def read(self, path, body=None, *, on_start=None):
        self.sent.append(("read", path, body))
        return self.preview if path == "/admin/preview" else {"tool_picks": self.saved, "rev": 7}

    async def write(self, path, body=None):
        self.sent.append(("write", path, body))
        return {}


def access(**fields):
    return ("write", "/agent/access/set", {"room": ROOM, **fields})


REFUSED = [
    ("write", "/admin/transfer", {}),
    ("write", "/admin/recovery/code", {}),
    ("read", "/admin/recovery/saved", {}),
    ("write", "/adopt/rotate", {}),
    ("write", "/code/share/answer", {}),
    # A repo's sharing and a waiting file: only the exact turn-off goes without the gate.
    ("write", "/code/repos/link", {"room": ROOM, "path": "C:\\code\\a"}),
    ("write", "/code/repos/rules", {"room": ROOM, "repo": "r", "shared": True}),
    ("write", "/code/repos/rules", {"room": ROOM, "repo": "r", "shared": 0}),
    ("write", "/code/repos/rules", {"room": ROOM, "repo": "r", "shared": False, "folders": []}),
    ("write", "/code/repos/rules", {"room": ROOM, "repo": "r"}),
    ("write", "/code/share/answer", {"room": ROOM, "id": "s", "allow": True}),
    ("write", "/code/share/answer", {"room": ROOM, "id": "s", "allow": 0}),
    ("write", "/code/share/answer", {"room": ROOM, "id": "s", "allow": False, "sha256": "x"}),
    ("write", "/code/share/content", {"room": ROOM}),
    ("write", "/admin/kick/", {}),
    ("write", "/admin/kick?x=1", {}),
    ("write", "/Admin/kick", {}),
    ("read", "/admin/kick", {}),
    ("read", "/chat/send", {}),
    ("write", "/admin/view", {}),
    ("read", "/presence/settings", {"room": ROOM, "typing": True}),
    ("read", "/code/share/setting", {"room": ROOM, "file_sharing": "on"}),
    ("write", "/admin/kick", {"room": ROOM}),
    ("write", "/admin/promote", {"room": ROOM}),
    ("write", "/admin/demote", {"room": ROOM}),
    ("write", "/admin/end", {"room": ROOM}),
    ("write", "/admin/mode", {"room": ROOM}),
    ("write", "/skills/approve", {"room": ROOM}),
    ("write", "/files/deletes/send", {"room": ROOM}),
    ("write", "/code/share/setting", {"room": ROOM, "file_sharing": "on"}),
    ("write", "/code/share/setting", {"room": ROOM, "file_sharing": "off", "x": 1}),
    ("write", "/admin/opt_in", {"room": ROOM}),
    ("write", "/skills/auto-approve", {"room": ROOM, "on": True}),
    ("write", "/skills/auto-approve", {"room": ROOM, "on": 0}),
    ("write", "/skills/auto-approve", {"room": ROOM, "on": False, "x": 1}),
    access(room_full_auto=True),
    access(room_full_auto=None),
    access(contribute=True),
    access(room_full_auto=False, contribute=True),
    access(contribute=False, was=1),
    access(tool_picks=["Read", "Shell"]),
    access(tool_picks=["WebFetch"]),
    access(tool_picks=[["Read"]]),
    access(tool_picks="Read"),
    access(tool_picks={"Read": 1}),
    access(tool_picks=["Read"], was="1"),
    access(tool_picks=["Read"], room_full_auto=True),
    ("write", "/admin/reinstate", {"room": ROOM, "member": "m"}),
    ("write", "/admin/setting", {"room": ROOM, "key": "name", "value": "x"}),
    ("write", "/admin/grant", {"room": ROOM, "member": "m", "grant": "invite", "on": True}),
    ("write", "/admin/grant", {"room": ROOM, "member": "m", "grant": "invite", "on": 0}),
    ("write", "/admin/powers", {"room": ROOM, "member": "m", "powers": ["invite"]}),
    ("write", "/admin/powers", {"room": ROOM, "member": "m", "powers": [], "x": 1}),
    ("write", "/admin/leave", {"room": ROOM, "delete_copy": True}),
    ("write", "/admin/leave", {"room": ROOM}),
    ("write", "/admin/leave", {"room": ROOM, "delete_copy": False, "recovery_code": "x"}),
]
SENT = [
    ("read", "/admin/view", {"room": ROOM}),
    ("read", "/presence/settings", {}),
    ("read", "/code/share/setting", {"room": ROOM}),
    ("write", "/code/share/setting", {"room": ROOM, "file_sharing": "off"}),
    ("write", "/code/share/setting", {"room": ROOM, "file_sharing": "ask"}),
    ("write", "/code/repos/rules", {"room": ROOM, "repo": "r", "shared": False}),
    ("write", "/code/share/answer", {"room": ROOM, "id": "s", "allow": False}),
    ("write", "/chat/send", {"room": ROOM, "text": "hi"}),
    ("write", "/admin/leave", {"room": ROOM, "delete_copy": False}),
    ("write", "/admin/grant", {"room": ROOM, "member": "m", "grant": "invite", "on": False}),
    ("write", "/admin/powers", {"room": ROOM, "member": "m", "powers": []}),
    ("write", "/skills/auto-approve", {"room": ROOM, "on": False}),
    access(room_full_auto=False),
    access(tool_picks=[]),
    access(tool_picks=["Read", "Grep"], was=7),
]


@pytest.mark.parametrize(("call", "path", "body"), REFUSED)
async def test_refused_before_the_daemon(call, path, body):
    daemon = Daemon()
    with pytest.raises(RoomsError) as error:
        await getattr(GuardedClient(daemon), call)(path, body)
    assert (error.value.code, daemon.sent) == ("refused", [])


@pytest.mark.parametrize(("call", "path", "body"), SENT)
async def test_allowed_calls_are_sent_as_given(call, path, body):
    daemon = Daemon()
    await getattr(GuardedClient(daemon), call)(path, body)
    assert daemon.sent == [(call, path, body)]


async def test_the_phone_client_sends_no_change_but_content():
    daemon = Daemon(saved=["Read"])
    phone = GuardedClient(daemon).for_phone()
    for path, body in (
        ("/join/vote", {"room": ROOM}),
        ("/report/opt-in", {"room": ROOM}),
        ("/admin/leave", {"room": ROOM, "delete_copy": False}),
        ("/agent/access/set", {"room": ROOM, "room_full_auto": False}),
    ):
        with pytest.raises(RoomsError):
            await phone.write(path, body)
    with pytest.raises(RoomsError):
        await phone.remove_picks(ROOM, ["Read"])
    with pytest.raises(RoomsError):
        await phone.write_if_no_dialog("/admin/reinstate", {"room": ROOM, "member": "m"})
    assert daemon.sent == []
    await phone.write("/chat/send", {"room": ROOM, "text": "hi"})
    assert [path for _, path, _ in daemon.sent] == ["/chat/send"]


PHONE_READS = {
    "/rooms/list",
    "/sync/status",
    "/admin/view",
    "/presence/view",
    "/join/requests",
    "/join/status",
    "/join/invites",
    "/join/invite/suggestions",
    "/events/unread",
    "/events/list",
    "/agent/access",
    "/agent/status",
    "/code/share/pending",
    "/chat/list",
    "/files/list",
    "/files/deletes",
}
PHONE_WRITES = {"/chat/send", "/presence/read", "/events/read"}


async def test_the_phone_client_reads_and_writes_exactly_these():
    # Every path the console has: a new one stays off the phone unless it is added here.
    daemon = Daemon()
    phone = GuardedClient(daemon).for_phone()
    for path in PATHS:
        for call in (phone.read, phone.write):
            with contextlib.suppress(RoomsError):
                await call(path, {"room": ROOM})
    assert {(call, path) for call, path, _ in daemon.sent} == {
        *(("read", path) for path in PHONE_READS),
        *(("write", path) for path in PHONE_WRITES),
    }


@pytest.mark.parametrize(
    ("preview", "is_sent"),
    [
        ({"allowed": True, "needs_dialog": False}, True),
        ({"allowed": True, "needs_dialog": True}, False),
        ({"allowed": True}, False),
        ({"allowed": True, "needs_dialog": 0}, False),
        ({"allowed": None, "needs_dialog": False}, False),
        ({"allowed": False, "needs_dialog": False}, False),
    ],
)
async def test_write_if_no_dialog_sends_only_on_a_clear_preview(preview, is_sent):
    daemon = Daemon(preview=preview)
    body = {"room": ROOM, "member": "m", "grant": "invite", "on": True}
    reply = await GuardedClient(daemon).write_if_no_dialog("/admin/grant", body)
    asked = {"room": ROOM, "op": "grant", "fields": {"member": "m", "grant": "invite"}}
    writes = [("write", "/admin/grant", body)] if is_sent else []
    assert daemon.sent == [("read", "/admin/preview", asked), *writes]
    assert reply == ({} if is_sent else None)


async def test_remove_picks_only_takes_away():
    daemon = Daemon(saved=["Read", "Shell"])
    client = GuardedClient(daemon)
    await client.remove_picks(ROOM, ["Read", "Agent"])
    assert daemon.sent[-1][2] == {"room": ROOM, "tool_picks": ["Shell"], "was": 7}
    await client.remove_picks(ROOM, ["Read", "Shell"])
    assert daemon.sent[-1][2] == {"room": ROOM, "tool_picks": []}  # all off needs no rev
    daemon.sent.clear()
    assert await client.remove_picks(ROOM, ["Agent"]) is None
    daemon.saved = ["Read", 1]
    with pytest.raises(RoomsError):
        await client.remove_picks(ROOM, ["Read"])
    assert [call for call, _, _ in daemon.sent] == ["read", "read"]


def test_only_the_service_builds_a_raw_client():
    source = Path(signal_console.__file__).parent
    builders = [
        path.relative_to(source).as_posix()
        for path in source.rglob("*.py")
        if "RoomsClient(" in path.read_text(encoding="utf-8")
    ]
    assert builders == ["rooms/service.py"]
