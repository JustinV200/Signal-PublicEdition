"""Sign-in: only `loggedIn` is read, from a fake claude; nothing else is kept or logged."""

import json
import logging
import sys
from pathlib import Path

import pytest

from claude_sessions.agents.claude import sign_in

pytestmark = pytest.mark.asyncio

EMAIL = "someone@example.com"


def _fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    script = tmp_path / "fake_claude.py"
    script.write_text(body, encoding="utf-8")
    monkeypatch.setattr(sign_in, "_command", lambda: [sys.executable, str(script)])


def _says(reply: object, code: int = 0) -> str:
    return f"import sys\nprint({json.dumps(reply)!r})\nsys.exit({code})\n"


@pytest.mark.parametrize(
    ("body", "answer"),
    [
        (_says({"loggedIn": True, "email": EMAIL}), True),
        # Signed out exits 1 with valid JSON.
        (_says({"loggedIn": False}, code=1), False),
        (f"print('{EMAIL}: not json')\n", None),
        (_says({"email": EMAIL}), None),
        (_says({"loggedIn": "yes"}), None),
        ("import time\ntime.sleep(60)\n", None),
    ],
)
async def test_reads_only_logged_in(
    body: str, answer: bool | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sign_in, "TIMEOUT_S", 3)
    _fake_claude(tmp_path, monkeypatch, body)

    assert await sign_in.is_signed_in() is answer


async def test_email_never_kept_or_logged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _fake_claude(tmp_path, monkeypatch, _says({"loggedIn": True, "email": EMAIL}))

    assert await sign_in.is_signed_in() is True
    _fake_claude(tmp_path, monkeypatch, _says({"loggedIn": False}))
    # Kept for a while; asked again when fresh.
    assert await sign_in.is_signed_in() is True
    assert await sign_in.is_signed_in(is_fresh=True) is False

    assert EMAIL not in caplog.text
    assert EMAIL not in repr(vars(sign_in))
