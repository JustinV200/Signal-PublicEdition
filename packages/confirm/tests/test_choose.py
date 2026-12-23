"""The choose dialog's parent side: only a listed option or the sanitized Other text comes back.

Answers are fed to read_choice as a child would print them, so no window
appears; one opt-in desktop test runs the real window (`uv run pytest -m desktop`).
"""

import json
import time

import pytest

from signal_confirm import choose_async, elide
from signal_confirm.choose_launcher import CHOOSE_COMMAND, read_choice
from signal_confirm.launcher import CHILD_START_GRACE_S, run_child_output_async
from signal_confirm.protocol import MAX_OTHER_CHARS, ChooseRequest

# A hostile label: a newline and a bidi override. The caller gets its own string back.
BIDI_OVERRIDE = "\u202e"
HOSTILE = f"Red\n{BIDI_OVERRIDE}eulB"
OPTIONS = (HOSTILE, "Square")
LONG = "x" * (MAX_OTHER_CHARS * 2)


def request(allow_other: bool = True) -> ChooseRequest:
    return ChooseRequest("title", "Which?", OPTIONS, "Square", allow_other, 5.0, 0.0)


@pytest.mark.parametrize(
    ("allow_other", "returncode", "printed", "expected"),
    [
        (True, 0, {"option": 0}, HOSTILE),
        (True, 0, {"option": 1}, "Square"),
        (True, 0, {"other": f"Green,\r\nnot{BIDI_OVERRIDE} listed"}, "Green, not listed"),
        (True, 0, {"other": LONG}, elide(LONG, MAX_OTHER_CHARS)),
        (True, 0, {}, None),
        (True, 0, {"other": " \u200b "}, None),
        (False, 0, {"other": "Green"}, None),
        (True, 0, {"option": 2}, None),
        (True, 0, {"option": -1}, None),
        (True, 0, {"option": True}, None),
        (True, 0, {"option": "0"}, None),
        (True, 2, {"option": 0}, None),
        (True, 0, "garbled", None),
    ],
    ids=[
        "first-option", "second-option", "other-sanitized", "other-long", "skipped",
        "other-blank", "other-not-allowed", "index-past-end", "index-negative",
        "index-bool", "index-string", "child-crashed", "garbled",
    ],
)  # fmt: skip
def test_only_a_listed_option_or_the_other_text_comes_back(
    allow_other: bool, returncode: int, printed: object, expected: str | None
) -> None:
    stdout = (printed if isinstance(printed, str) else json.dumps(printed)).encode()

    answer = read_choice(request(allow_other), returncode, stdout, b"")

    assert answer == expected


@pytest.mark.asyncio
async def test_bad_requests_skip_without_a_dialog() -> None:
    # Recommended must be listed, and there must be at least one option.
    assert await choose_async("t", "q", ["A"], recommended="B") is None
    assert await choose_async("t", "q", []) is None
    # The real child refuses a malformed request before any window appears.
    returncode, _, _ = await run_child_output_async(CHOOSE_COMMAND, b"not json", 30.0)
    assert returncode != 0


@pytest.mark.desktop
@pytest.mark.asyncio
async def test_real_choose_dialog_skips_itself_after_the_timeout() -> None:
    started = time.monotonic()
    answer = await choose_async(
        "signal_confirm test", "This skips itself in 1 second.", ["A", "B"], timeout_s=1
    )
    assert answer is None
    assert time.monotonic() - started < CHILD_START_GRACE_S
