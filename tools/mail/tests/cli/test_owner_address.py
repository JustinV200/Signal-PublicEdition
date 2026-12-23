"""Security boundary for the owner's own address, which `mail send-self` mails with no dialog.

A bad address file sends nothing, and the command saves only one plain address.
"""

import json
from pathlib import Path

import pytest
from support.fakes import ALT, OWN_ADDRESS, FakeSession, make_service

from mail_tool.cli import check, main
from mail_tool.config import SET_COMMAND
from mail_tool.errors import MailError

EVIL = "evil@example.com"
SEND = ("POST", "messages/send")


@pytest.mark.parametrize(
    ("saved", "is_sent"),
    [
        pytest.param(None, False, id="missing"),
        pytest.param(b"", False, id="empty"),
        pytest.param(b" \n", False, id="blank"),
        pytest.param(b"me@example", False, id="malformed"),
        pytest.param(f"{OWN_ADDRESS}, {EVIL}".encode(), False, id="two addresses"),
        pytest.param(f"{OWN_ADDRESS}\n{EVIL}\n".encode(), False, id="two lines"),
        pytest.param(f"{OWN_ADDRESS}\r\nBcc: {EVIL}".encode(), False, id="header"),
        pytest.param(f"Me <{OWN_ADDRESS}>".encode(), False, id="display name"),
        pytest.param(OWN_ADDRESS.encode("utf-16"), False, id="not utf-8"),
        # One good address that no signed-in account has: never mailed from another account.
        pytest.param(EVIL.encode(), False, id="someone else"),
        pytest.param(f"{OWN_ADDRESS}\n".encode(), True, id="right"),
        pytest.param(f"\ufeff{OWN_ADDRESS}\r\n".encode(), True, id="right, from PowerShell"),
    ],
)
def test_only_one_right_address_is_mailed(own_address_file: Path, saved, is_sent) -> None:
    own_address_file.unlink()
    if saved is not None:
        own_address_file.write_bytes(saved)
    session = FakeSession({SEND: {"id": "m1"}})
    service = make_service(session, None, ALT)

    if is_sent:
        assert service.send_to_self("Hi", "hi")["to"] == OWN_ADDRESS
        return
    with pytest.raises(MailError) as refusal:
        service.send_to_self("Hi", "hi")
    assert session.calls == []
    if saved != EVIL.encode():
        assert SET_COMMAND in str(refusal.value) and EVIL not in str(refusal.value)


@pytest.mark.parametrize(
    ("new", "exit_code", "after"),
    [("new@example.com", 0, "new@example.com"), (f"{OWN_ADDRESS},{EVIL}", 2, OWN_ADDRESS)],
    ids=["one address", "two addresses"],
)
def test_the_command_saves_only_one_plain_address(
    own_address_file: Path, new, exit_code, after
) -> None:
    assert main(["owner-address", new]) == exit_code
    assert own_address_file.read_text("utf-8").strip() == after


def test_check_says_in_words_that_the_address_is_missing(
    own_address_file: Path, monkeypatch, capsys
) -> None:
    own_address_file.unlink()
    monkeypatch.setattr(check, "find_problem", lambda *_: None)

    assert main(["check"]) == 0

    summary = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert "address is missing" in summary["words"] and summary["command"] == SET_COMMAND
