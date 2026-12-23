"""request_login: bad input never reaches the vault, and results never echo vault text."""

import logging
from types import SimpleNamespace

import pytest
from support.fakes import FakeLoginFiller

from browser_tool.actions import ActionError, request_login
from browser_tool.credentials import AddResult, VaultUnavailableError

GOOD = ("gh", "GitHub", "https://github.com")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("credential_id", "name", "origin"),
    [
        ("Bad", "GitHub", "https://github.com"),
        ("gh\n", "GitHub", "https://github.com"),
        ("a" * 65, "GitHub", "https://github.com"),
        ("gh", "  ", "https://github.com"),
        ("gh", "bell\x07", "https://github.com"),
        ("gh", "GitHub", ""),
        ("gh", "GitHub", "https://" + "a" * 293),
    ],
)
async def test_bad_requests_never_reach_the_vault(credential_id, name, origin):
    filler = FakeLoginFiller()
    with pytest.raises(ActionError):
        await request_login(SimpleNamespace(filler=filler), credential_id, name, origin)
    assert filler.add_calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("result", "error", "expected"),
    [
        (AddResult(True, "added", "gh"), None, "added gh: "),
        (AddResult(False, "cancelled", "gh"), None, "not added: cancelled"),
        (AddResult(False, "has spaces!", "gh"), None, "not added: error"),
        (None, RuntimeError("hunter2"), "not added: error"),
        (None, VaultUnavailableError("vault not installed"), "vault not installed"),
    ],
)
async def test_results_are_worded_safely(result, error, expected, caplog):
    caplog.set_level(logging.DEBUG)
    filler = FakeLoginFiller(error=error)
    if result:
        filler.add_result = result
    text = await request_login(SimpleNamespace(filler=filler), *GOOD)
    assert text.startswith(expected)
    assert filler.add_calls == [GOOD]
    assert "hunter2" not in text + caplog.text
