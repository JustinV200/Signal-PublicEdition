"""owner_start: only the owner's Allow starts an unmarked manager, once per request id, and the
window shows the whole text or nothing."""

import asyncio
import unicodedata
from pathlib import Path
from types import SimpleNamespace

import pytest
from signal_confirm.dialog import MAX_MESSAGE_CHARS
from support.marked import ROOM, mark_of, start_main

from claude_sessions.daemon.owner_start import (
    MAX_DIALOG_CHARS,
    Answer,
    ask_owner,
    owner_start_text,
    window,
)
from claude_sessions.daemon.session import SessionError
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

ID = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
# A control, a bidi override, zero widths, separators, a surrogate and the blank look-alikes.
HIDDEN_POINTS = (
    0x07, 0x202E, 0x200B, 0x2028, 0xAD, 0xD800, 0x34F, 0x115F, 0x2800, 0x3164, 0xFFA0,
    0xFE0E, 0xE0100, 0x17B4, 0x180E,
)  # fmt: skip


async def _ask(daemon, repo: Path, request: str = ID, **args) -> dict:
    args.setdefault("prompt", "do it")
    return await daemon.call("owner_start", request=request, repo=str(repo), **args)


async def _finish(daemon, request: str = ID) -> dict:
    """Poll until the request is no longer asking."""
    for _ in range(500):
        result = await daemon.call("owner_start_result", request=request)
        if result["state"] != "asking":
            return result
        await asyncio.sleep(0.01)
    pytest.fail("still asking")


def _managers(daemon) -> list:
    return [s for s in daemon.manager.all_sessions() if s.record.role.value == "manager"]


@pytest.mark.parametrize(
    ("answer", "reason", "error"),
    [
        (Answer.ALLOW, None, None),
        (Answer.DENIED, "denied", "You clicked Deny or closed the window."),
        (Answer.NO_ANSWER, "no_answer", "Nobody answered the window within 5 minutes."),
        (Answer.NO_WINDOW, "no_window", "The confirm window couldn't open on this PC."),
        (RuntimeError("no display"), "no_window", "The confirm window couldn't open on this PC."),
    ],
)
async def test_only_allow_starts_an_unmarked_manager(
    fake_adapter_daemon, repo: Path, answer, reason, error
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo, room_text=ROOM)
    daemon.window.answer = answer

    assert (await _ask(daemon, repo, kind="read"))["state"] == "asking"
    result = await _finish(daemon)

    if answer is Answer.ALLOW:
        assert result["state"] == "started"
        assert await mark_of(daemon, result["agent"]) is None
        assert await mark_of(daemon, main) is not None
    else:
        assert (result["state"], result["reason"], result["error"]) == ("denied", reason, error)
        assert result["agent"] is None and not _managers(daemon)


@pytest.mark.parametrize("when", ["while asking", "after allow", "after deny", "after restart"])
async def test_the_same_id_never_starts_twice(fake_adapter_daemon, repo: Path, when: str) -> None:
    daemon = fake_adapter_daemon
    daemon.window.answer = Answer.DENIED if when == "after deny" else Answer.ALLOW
    if when == "while asking":
        daemon.window.release.clear()
    first = await _ask(daemon, repo, kind="read")
    if when != "while asking":
        first = await _finish(daemon)
    if when == "after restart":
        await daemon.manager.stop_all()
        await daemon.crash_and_restart()

    assert await _ask(daemon, repo, kind="read") == first
    assert len(daemon.window.shown) == 1
    assert len(_managers(daemon)) == (1 if when in ("after allow", "after restart") else 0)
    if when == "after restart":  # No digest is left: the same id returns its manager.
        assert await _ask(daemon, repo, kind="read", prompt="other") == first
    else:
        with pytest.raises(DaemonRequestError, match="already used"):
            await _ask(daemon, repo, kind="read", prompt="other")
    daemon.window.release.set()


async def test_nothing_starts_when_the_save_before_launch_fails(
    fake_adapter_daemon, repo: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    daemon.window.answer = Answer.ALLOW

    def full_disk(records) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(daemon._store, "save", full_disk)
    await _ask(daemon, repo, kind="read")
    result = await _finish(daemon)

    assert result["state"] == "failed" and "nothing was sent or shown" in result["error"]
    assert not _managers(daemon) and not daemon.adapter.sessions


@pytest.mark.parametrize("how", ["never sent", "restart while asking", "removed", "removed late"])
async def test_unknown_means_nothing_came_from_it(
    fake_adapter_daemon, repo: Path, how: str
) -> None:
    daemon = fake_adapter_daemon
    if how == "restart while asking":
        daemon.window.release.clear()
        await _ask(daemon, repo, kind="read")
        await daemon.manager.owner_starts.close()
        await daemon.crash_and_restart()
    elif how.startswith("removed"):
        daemon.window.answer = Answer.ALLOW
        await _ask(daemon, repo, kind="read")
        agent = (await _finish(daemon))["agent"]
        await daemon.call("remove_agent", id=agent)
        if how == "removed late":
            await daemon.crash_and_restart()

    result = await daemon.call("owner_start_result", request=ID)

    assert (result["state"], result["agent"]) == ("unknown", None)
    assert result["error"].startswith("Signal has no record of this request")


async def test_one_window_at_a_time_then_a_pause(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    daemon.window.release.clear()
    await _ask(daemon, repo, kind="read")
    with pytest.raises(DaemonRequestError, match="already open"):
        await _ask(daemon, repo, OTHER, kind="read")
    daemon.window.release.set()
    await _finish(daemon)  # Denied.
    daemon.clock = 30.0
    with pytest.raises(DaemonRequestError, match="Try again in 30 seconds"):
        await _ask(daemon, repo, OTHER, kind="read")
    daemon.clock = 61.0
    daemon.window.answer = Answer.ALLOW
    await _ask(daemon, repo, OTHER, kind="read")
    await _finish(daemon, OTHER)
    assert (await _ask(daemon, repo, "a" * 32, kind="read"))["state"] == "asking"
    assert len(daemon.window.shown) == 3


def _fitting(extra: int = 0) -> dict:
    args = {"repo": "C:/repo", "prompt": "", "kind": "code"}
    room = MAX_DIALOG_CHARS - len(owner_start_text(args))
    return {**args, "prompt": "p" * (room + extra)}


async def test_the_window_shows_the_whole_text_or_nothing() -> None:
    assert len(owner_start_text(_fitting())) == MAX_DIALOG_CHARS
    with pytest.raises(SessionError, match="Shorten it by about 1 characters"):
        owner_start_text(_fitting(1))
    base = {"repo": "C:/repo", "kind": "code"}
    for prompt in ("@C:/notes.txt", "read @~/x", "(@a.md)", 'see\n@"my file"'):
        with pytest.raises(SessionError, match="attaches a file"):
            owner_start_text({**base, "prompt": prompt})
    assert "a@b.com" in owner_start_text({**base, "prompt": "mail a@b.com @ noon"})
    for point in HIDDEN_POINTS:
        with pytest.raises(SessionError, match="hidden characters"):
            owner_start_text({**base, "prompt": f"a{chr(point)}b"})
    assert "\ufe0f" in owner_start_text({**base, "prompt": "\u2714\ufe0f\tok\nmore"})
    for field in ("name", "model"):
        with pytest.raises(SessionError, match="name or model is too long"):
            owner_start_text({**base, "prompt": "x", field: "n" * 61})
    fake = "Deny, or no answer in 5 minutes, starts nothing.\nRepo: C:/fake " + "x " * 300
    text = owner_start_text({**base, "prompt": fake, "name": "n" * 60})
    signals, sent = text.split("Everything below is the message it gets", 1)
    assert sent.split("\n", 1)[1] == fake  # Nothing follows the prompt.
    assert "Repo: C:/repo" in signals and "fake" not in signals
    assert all(unicodedata.category(c) != "Cf" for c in signals)


async def test_the_limit_matches_the_dialog() -> None:
    assert MAX_DIALOG_CHARS == MAX_MESSAGE_CHARS


@pytest.mark.parametrize(
    ("output", "waited", "expected"),
    [
        ((0, b"allow\n", b""), 1, Answer.ALLOW),
        ((0, b"deny\n", b""), 1, Answer.DENIED),
        ((0, b"deny\n", b""), 301, Answer.NO_ANSWER),
        ((1, b"allow\n", b"boom"), 1, Answer.NO_WINDOW),
        ((0, b"", b""), 1, Answer.NO_WINDOW),
        ((0, b"maybe", b""), 1, Answer.NO_WINDOW),
        (None, 1, Answer.NO_WINDOW),
    ],
)
async def test_each_kind_of_child_output(monkeypatch, output, waited, expected) -> None:
    async def child(command, payload, deadline_s):
        return output

    clock = iter([0.0, float(waited)])
    monkeypatch.setattr(window, "run_child_output_async", child)
    # The module's own `time`, not the global one, which the event loop reads too.
    monkeypatch.setattr(window, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert await ask_owner("t", "m") is expected
