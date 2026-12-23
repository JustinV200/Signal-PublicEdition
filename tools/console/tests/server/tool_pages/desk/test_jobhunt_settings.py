"""The job hunt settings CLI helper and the attachment saver (the security boundary)."""

from datetime import date

import pytest

from signal_console.server.tool_pages.desk.jobhunt import settings_cli
from signal_console.server.tool_pages.desk.jobhunt.attachments import (
    MAX_ATTACH_BYTES,
    AttachRefused,
    AttachTooLarge,
    safe_name,
    save_attachment,
)

TODAY = date(2026, 12, 15)
PDF = b"%PDF-1.7 body"
FULL_BODY = {
    "schedule": {"mode": "times", "times": ["09:00", "14:00"], "every_hours": 3},
    "pause": {"paused": True, "until": "2026-12-20"},
    "run": {"per_run": 5, "roles": ["-x", "ML engineer"]},
}
FULL_ARGV = [
    *("config", "set", "--mode=times", "--time=09:00", "--time=14:00", "--every-hours=3"),
    *("--paused=true", "--paused-until=2026-12-20", "--per-run=5"),
    *("--role=-x", "--role=ML engineer"),
]


@pytest.mark.parametrize(
    ("body", "argv"),
    [
        (FULL_BODY, FULL_ARGV),
        (
            {"pause": {"paused": False, "until": None}},
            ["config", "set", "--paused=false", "--paused-until="],
        ),
        (
            {"run": {"sources": [], "level": ""}, "scan": {"searches": ["a {grad_year}"]}},
            ["config", "set", "--source=", "--level=", "--search=a {grad_year}"],
        ),
    ],
)
def test_settings_argv(body, argv):
    assert settings_cli.settings_argv(body) == argv


@pytest.mark.parametrize(
    "body",
    [
        {"run": {"per_run": True}},
        {"run": {"model": 5}},
        {"run": {"nope": 1}},
        {"other": {}},
        {"run": {"roles": ["x"] * 31}},
        {"schedule": {"days": []}},
        {"run": {"model": "x" * 201}},
        {"run": {"roles": ["a\nb"]}},
        {},
    ],
)
def test_settings_argv_refuses_before_any_call(body):
    with pytest.raises(ValueError):
        settings_cli.settings_argv(body)


class Unread:
    """A body stream that must never be read."""

    def iter_chunked(self, n):
        raise AssertionError("the body was read")


class Chunks:
    """A body stream that yields its bytes in `n`-sized chunks."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    async def iter_chunked(self, n):
        for start in range(0, len(self.data), n):
            yield self.data[start : start + n]


@pytest.mark.parametrize(
    "raw",
    [
        *("../x.pdf", "..\\x.pdf", "C:x.pdf", "a/b.pdf", "x.exe", "x", "", "..", ".pdf", "...pdf"),
        *("/etc/x.pdf", "\\\\srv\\s\\x.pdf", "x.pdf:stream", "x.pdf.", "x.pdf "),
    ],
)
def test_safe_name_refuses(raw):
    with pytest.raises(AttachRefused):
        safe_name(raw, TODAY)


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("x.PDF", "2026-12-15-x.pdf"),
        ("résumé (final).pdf", "2026-12-15-r-sum-final.pdf"),
        ("CON.pdf", "2026-12-15-CON.pdf"),
        ("nul.txt", "2026-12-15-nul.txt"),
        ("x\x00.pdf", "2026-12-15-x.pdf"),
    ],
)
def test_safe_name_cleans(raw, name):
    assert safe_name(raw, TODAY) == name


@pytest.mark.parametrize(
    ("name", "data", "declared", "error"),
    [
        ("x.pdf", b"not a pdf", None, AttachRefused),
        ("x.docx", PDF, None, AttachRefused),
        ("x.txt", b"a\x00b", None, AttachRefused),
        ("x.md", b"\xff\xfe", None, AttachRefused),
        ("x.pdf", b"", None, AttachRefused),
        ("x.pdf", Unread(), MAX_ATTACH_BYTES + 1, AttachTooLarge),
        ("x.pdf", PDF + b"0" * MAX_ATTACH_BYTES, None, AttachTooLarge),
    ],
    ids=["not-pdf", "docx-as-pdf", "nul", "bad-utf8", "empty", "declared-big", "stream-big"],
)
async def test_save_attachment_refuses_and_leaves_nothing(tmp_path, name, data, declared, error):
    folder = tmp_path / "attachments"
    stream = data if isinstance(data, Unread) else Chunks(data)

    with pytest.raises(error):
        await save_attachment(stream, declared, name, folder)

    assert not folder.exists() or list(folder.iterdir()) == []


async def test_save_attachment_never_overwrites(tmp_path):
    folder = tmp_path / "attachments"
    name = safe_name("x.pdf", TODAY)

    first = await save_attachment(Chunks(PDF), len(PDF), name, folder)
    second = await save_attachment(Chunks(PDF + b"2"), None, name, folder)
    third = await save_attachment(Chunks(PDF), None, name, folder)

    assert (first, second, third) == (name, "2026-12-15-x-2.pdf", "2026-12-15-x-3.pdf")
    assert (folder / first).read_bytes() == PDF


async def test_a_long_name_stays_inside_the_note_file_pattern_after_a_suffix(tmp_path):
    name = safe_name("a" * 200 + ".pdf", TODAY)
    first = await save_attachment(Chunks(PDF), None, name, tmp_path)
    second = await save_attachment(Chunks(PDF), None, name, tmp_path)

    assert settings_cli.NOTE_FILE.fullmatch(first) and settings_cli.NOTE_FILE.fullmatch(second)
