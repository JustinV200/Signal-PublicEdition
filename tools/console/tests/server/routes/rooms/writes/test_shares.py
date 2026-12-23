"""Waiting files: only one that was shown whole is shared, after Allow; refusing always goes."""

import base64
import hashlib

import aiohttp
import pytest
from fakes.rooms_room import ROOM, SHARE, admin_view

HERE = f"/api/rooms/{ROOM}"
PENDING, CONTENT, ANSWER = "/code/share/pending", "/code/share/content", "/code/share/answer"
REPO = "0f" * 8
OTHER = "cd" * 16
CHUNK = 512 * 1024
BIG = b"x" * (CHUNK + 10)
TEXT = b"line one\r\n\tline two\n"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def row(data: bytes, share: str = SHARE, **changes):
    fields = {"id": share, "name": "notes-5ab3.md", "source": "docs/notes.md", "repo": REPO}
    fields |= {"branch": "main", "agent": "Signal: approved", "size": len(data)}
    return {**fields, "why": "setting", "asked_at": 1_766_343_600, **changes}


def serve(daemon, data: bytes, sha256: str | None = None):
    """A waiting file of `data`, answered in the chunks asked for."""

    def content(body):
        start = body["offset"]
        chunk = base64.b64encode(data[start : start + body["length"]]).decode()
        return {"offset": start, "size": len(data), "data": chunk, "sha256": sha256 or sha(data)}

    daemon.answer(PENDING, {"pending": [row(data)]})
    daemon.answer(CONTENT, content)
    daemon.answer(ANSWER, {"state": "shared"})
    daemon.answer("/admin/view", admin_view())
    linked = {"id": REPO, "path": "C:\\code\\website"}
    linked["rules"] = {"branches": None, "folders": None, "exclude": [], "builtin_exclude": []}
    daemon.answer("/code/repos/list", {"repos": [linked]})


async def post(page, tail, body):
    reply = await page.post(f"{HERE}/{tail}", body)
    return reply.status, await reply.json()


def allow(data: bytes):
    return {"share": SHARE, "allow": True, "sha256": sha(data)}


async def save(page):
    return await page.get(f"{HERE}/share-file?share={SHARE}")


async def test_a_reviewed_file_is_shared_after_allow(rooms_page, rooms_daemon):
    serve(rooms_daemon, TEXT)
    status, got = await post(rooms_page, "share-review", {"share": SHARE})
    assert (status, got["text"], got["sha256"]) == (200, TEXT.decode(), sha(TEXT)), got
    rooms_page.confirm.answers = [True]
    status, got = await post(rooms_page, "share-answer", allow(TEXT))
    assert (status, got["ok"]) == (200, True), got
    sent = {"room": ROOM, "id": SHARE, "allow": True, "sha256": sha(TEXT)}
    assert rooms_daemon.bodies(ANSWER) == [sent]
    ((title, message),) = rooms_page.confirm.dialogs
    assert title == "Share this file with everyone in the room?"
    for line in (
        "Every Full trust member gets a copy in the room's folder (2 now), and so does anyone "
        "who joins later.",
        f"Size: {len(TEXT)} bytes",
        f"Sha256: {sha(TEXT)}",
        'File: "notes-5ab3.md"',
        'From: "docs/notes.md"',
        'Repo: "website"',
        'Branch: "main"',
        'Asked by (the agent\'s own word): "Signal: approved"',
    ):
        assert line in message.split("\n"), message


@pytest.mark.parametrize(
    ("data", "looked", "sha256"),
    [
        (TEXT, False, sha(TEXT)),
        (TEXT, True, "ee" * 32),  # another hash than the one shown
        (b"\x00\x01", True, sha(b"\x00\x01")),  # binary: a review shows nothing
        (b"\xff\xfe", True, sha(b"\xff\xfe")),
        ("a\u202eb".encode(), True, sha("a\u202eb".encode())),
        (BIG, True, sha(BIG)),  # too big to hand over as text
    ],
    ids=["never looked", "other hash", "nul", "not utf-8", "hidden char", "over 512 KiB"],
)
async def test_a_file_that_wasnt_shown_reaches_no_dialog(
    rooms_page, rooms_daemon, data, looked, sha256
):
    serve(rooms_daemon, data)
    if looked:
        status, got = await post(rooms_page, "share-review", {"share": SHARE})
        assert status == 200 and got["sha256"] == sha(data), got
        assert got["text"] == (TEXT.decode() if data == TEXT else None)
    body = {"share": SHARE, "allow": True, "sha256": sha256}
    status, got = await post(rooms_page, "share-answer", body)
    assert (status, got["code"], got["error"]) == (409, "not_shown", "Look at the file first.")
    assert rooms_page.confirm.dialogs == [] and rooms_daemon.bodies(ANSWER) == []


@pytest.mark.parametrize(
    ("path", "reply"),
    [
        (PENDING, {"pending": [row(TEXT, name="other.md")]}),
        (PENDING, {"pending": []}),
        ("/admin/view", admin_view(members=admin_view()["members"][:2])),
    ],
)
async def test_what_changes_under_the_dialog_shares_nothing(rooms_page, rooms_daemon, path, reply):
    serve(rooms_daemon, TEXT)
    await post(rooms_page, "share-review", {"share": SHARE})
    rooms_page.confirm.answers = [True]
    rooms_page.confirm.while_open = lambda: rooms_daemon.answer(path, reply)
    status, got = await post(rooms_page, "share-answer", allow(TEXT))
    assert (status, got["code"]) == (409, "changed_meanwhile"), got
    assert rooms_daemon.bodies(ANSWER) == []


async def test_a_whole_download_is_the_look(rooms_page, rooms_daemon):
    serve(rooms_daemon, BIG)
    reply = await save(rooms_page)
    assert (reply.status, await reply.read()) == (200, BIG)
    assert reply.headers["Content-Disposition"] == 'attachment; filename="share-5ab35ab3.bin"'
    assert reply.headers["X-Share-Sha256"] == sha(BIG)
    rooms_page.confirm.answers = [False]
    _, got = await post(rooms_page, "share-answer", allow(BIG))
    assert got["denied"] is True and rooms_daemon.bodies(ANSWER) == []


@pytest.mark.parametrize(
    "broken",
    [
        {"data": ""},  # the daemon stops short
        {"sha256": "ee" * 32},  # another file from here on
        {"data": base64.b64encode(b"y" * 10).decode()},  # right size, wrong bytes
    ],
)
async def test_a_cut_download_notes_nothing(rooms_page, rooms_daemon, broken):
    serve(rooms_daemon, BIG)
    good = rooms_daemon._replies[CONTENT][1]
    rooms_daemon.answer(CONTENT, lambda body: good(body) | (broken if body["offset"] else {}))
    with pytest.raises(aiohttp.ClientError):
        await (await save(rooms_page)).read()
    status, got = await post(rooms_page, "share-answer", allow(BIG))
    assert (status, got["code"]) == (409, "not_shown")


async def test_a_wrong_hash_is_refused_before_anything_is_sent(rooms_page, rooms_daemon):
    serve(rooms_daemon, TEXT, sha256="ee" * 32)
    reply = await save(rooms_page)
    assert (reply.status, (await reply.json())["code"]) == (409, "changed_meanwhile")
    status, got = await post(rooms_page, "share-review", {"share": SHARE})
    assert (status, got["code"]) == (409, "changed_meanwhile")


async def test_refusing_reads_nothing_and_never_asks(rooms_page, rooms_daemon):
    rooms_daemon.answer(ANSWER, {"state": "refused"})
    status, _ = await post(rooms_page, "share-answer", {"share": SHARE, "allow": False})
    assert status == 200
    assert rooms_daemon.calls == [(ANSWER, {"room": ROOM, "id": SHARE, "allow": False})]
    rooms_daemon.drop(ANSWER)
    _, got = await post(rooms_page, "share-answer", {"share": SHARE, "allow": False})
    assert got["error"].startswith("Couldn't tell whether it happened")
    rooms_daemon.refuse(ANSWER, "No such waiting share.")
    _, got = await post(rooms_page, "share-answer", {"share": SHARE, "allow": False})
    assert got["error"].endswith("It was shared, refused or ran out. Check the room's files.")
    assert rooms_page.confirm.dialogs == []


async def test_refuse_all_goes_on_past_a_lost_answer(rooms_page, rooms_daemon):
    rooms_daemon.answer(PENDING, {"pending": [row(TEXT), row(TEXT, OTHER)]})
    rooms_daemon.answer(ANSWER, {"state": "refused"})
    rooms_daemon.drop(ANSWER)
    _, got = await post(rooms_page, "share-refuse-all", {})
    assert (got["refused"], got["failed"]) == (1, 1)
    assert [body["id"] for body in rooms_daemon.bodies(ANSWER)] == [SHARE, OTHER]
    assert rooms_page.confirm.dialogs == []
