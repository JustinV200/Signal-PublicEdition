"""strip_paths on hostile and ordinary text: it stays quick and leaves prose alone."""

import time
from pathlib import Path

import pytest

from signal_rooms.code.ask.model import MAX_RAW_ANSWER_CHARS
from signal_rooms.code.ask.strip import strip_paths

NAME = "signal-rooms-ask-abcd1234-xyz12345"
FOLDER = Path.home() / "Temp" / NAME


@pytest.mark.parametrize(
    "unit",
    [
        "/",
        " /",
        "\\",
        "%5c",
        "c:/",
        "file:/",
        "c:" + "/" * 50,
        "/" * 300 + NAME,
        "Users/",
        "Users\\\n",
        # One run as long as the whole answer (a short id: pytest puts it in an env var).
        pytest.param(Path.home().parent.name + "\\\n" * MAX_RAW_ANSWER_CHARS, id="wrapped"),
    ],
)
def test_hostile_text_is_quick(unit):
    # Only as many copies as fill an answer: a long unit times its full length is many GB.
    text = (unit * (MAX_RAW_ANSWER_CHARS // len(unit) + 1))[:MAX_RAW_ANSWER_CHARS]
    start = time.perf_counter()
    strip_paths(text, FOLDER)
    # Linear takes well under a second; the quadratic form took minutes.
    assert time.perf_counter() - start < 10


def test_prose_before_a_path_is_kept():
    text = f"Use and / or in the handler, see /c/Users/x/{NAME}/tree/app.py"
    assert strip_paths(text, FOLDER) == "Use and / or in the handler, see app.py"
