"""fill_login's model-facing text can't carry a value through the reason."""

import pytest

from browser_tool.credentials import FillResult, format_fill_result, linux_hint


def test_fill_result_is_ok_or_a_reason_code():
    assert format_fill_result(FillResult(ok=True, reason="filled")) == "ok"
    result = format_fill_result(FillResult(ok=False, reason="origin_mismatch"))
    assert result == "failed: origin_mismatch"


def test_reason_that_is_not_a_code_cannot_carry_a_value():
    assert format_fill_result(FillResult(ok=False, reason="password is hunter2")) == "failed: error"
    assert format_fill_result(FillResult(ok=False, reason="Hunter2")) == "failed: error"


@pytest.mark.parametrize(
    ("reason", "platform", "environ", "expected"),
    [
        ("locked", "win32", {}, ""),
        ("denied", "linux", {}, "no desktop session"),
        ("locked", "linux", {"DISPLAY": ":0"}, "passphrase"),
        ("denied", "linux", {"DISPLAY": ":0"}, ""),
        ("origin_mismatch", "linux", {}, ""),
    ],
)
def test_linux_hint_says_what_the_owner_has_to_do(reason, platform, environ, expected):
    hint = linux_hint(reason, platform, environ)
    assert expected in hint if expected else hint == ""
