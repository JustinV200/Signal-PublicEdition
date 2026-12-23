"""`calendar add` expects --email, else the account signed in before, else the owner's address."""

from pathlib import Path

import pytest

from calendar_tool.auth import SCOPES, StoredSignIn, save_sign_in
from calendar_tool.cli import commands, main

OWN = "me@example.com"


@pytest.mark.parametrize(
    ("saved", "args", "expected"),
    [
        (f"{OWN}\n", [], OWN),
        (f"{OWN}\n", ["--email", "other@example.com"], "other@example.com"),
        (None, [], None),
        ("", [], None),
        (f"{OWN}, other@example.com", [], None),
    ],
    ids=["saved", "given", "missing", "empty", "two addresses"],
)
def test_first_add_expects_the_saved_address(
    tmp_path: Path, monkeypatch, capsys, saved, args, expected
) -> None:
    path = tmp_path / "owner-address.txt"
    if saved is not None:
        path.write_text(saved, encoding="utf-8")
    asked: list[str] = []
    monkeypatch.setattr(commands, "OWNER_ADDRESS_PATH", path)
    monkeypatch.setattr(commands, "TOKEN_PATH", tmp_path / "token.bin")
    monkeypatch.setattr(commands, "sign_in", lambda _paths, email: asked.append(email) or email)

    code = main(["add", *args])

    assert asked == ([expected] if expected else [])
    assert code == (0 if expected else 2)
    if not expected:
        assert "setup step mail email" in capsys.readouterr().err


def test_signing_in_again_expects_the_same_account(tmp_path: Path, monkeypatch) -> None:
    # The calendar's account may differ from the address the digest emails go to.
    token_path = tmp_path / "token.bin"
    save_sign_in(token_path, StoredSignIn("calendar@example.com", "token", SCOPES))
    (tmp_path / "owner-address.txt").write_text(OWN, encoding="utf-8")
    asked: list[str] = []
    monkeypatch.setattr(commands, "OWNER_ADDRESS_PATH", tmp_path / "owner-address.txt")
    monkeypatch.setattr(commands, "TOKEN_PATH", token_path)
    monkeypatch.setattr(commands, "sign_in", lambda _paths, email: asked.append(email) or email)

    assert main(["add"]) == 0
    assert asked == ["calendar@example.com"]
