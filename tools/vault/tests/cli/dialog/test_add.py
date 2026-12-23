"""`vault dialog add`: the window's values are sealed, and no secret is ever printed or logged."""

import asyncio
import json

import pytest

from vault.cli.lock import dialog_lock
from vault.cli.main import main
from vault.dialogs.reply import DialogReply, reply_line
from vault.dialogs.requests import LoginDialogResult
from vault.secret import Secret
from vault.store import (
    DEFAULT_POLICY,
    CredentialMeta,
    load_vault,
    save_vault,
    seal_credential,
    unlocked_dek,
)
from vault.unlock import UnlockError
from vault.unlock.hello import HelloUnlocker

NEW_USER = "forum-user"
NEW_PASSWORD = "Forum-Pa55!"
ADD = ["dialog", "add", "forum", "--name=Forum", "--origin=https://forum.example.test"]


def _saved() -> LoginDialogResult:
    return LoginDialogResult("saved", Secret(NEW_USER), Secret(NEW_PASSWORD))


def _audit(cli) -> list[dict]:
    return [json.loads(line) for line in cli.audit_path.read_text("utf-8").splitlines()]


def test_add_saves_what_the_window_returns_and_prints_no_secret(cli):
    cli.login_results.append(_saved())

    code = main([*ADD, "--via=page"], cli.context())

    assert code == 0
    assert cli.output == [reply_line(DialogReply("added", "forum", "Forum"))]
    assert cli.open_login("forum") == (NEW_USER, NEW_PASSWORD)
    for text in (
        "\n".join(cli.output),
        cli.store_path.read_text("utf-8"),
        cli.audit_path.read_text("utf-8"),
    ):
        assert NEW_USER not in text and NEW_PASSWORD not in text
    (line,) = _audit(cli)
    assert (
        line.items()
        >= {
            "event": "add",
            "credential_id": "forum",
            "result": "added",
            "via": "page",
        }.items()
    )
    (request,) = cli.login_requests
    assert request.is_never_confirm is False and request.warning is None


def _block_with_lock(cli):
    lock = dialog_lock(cli.lock_path)
    lock.__enter__()
    return lock


def _remove_store(cli):
    cli.store_path.unlink()


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("cancelled", "cancelled"),
        ("timed_out", "timed_out"),
        ("locked", "locked"),
        ("exists_before", "exists"),
        ("exists_after", "exists"),
        ("busy", "busy"),
        ("no_vault", "no_vault"),
    ],
)
def test_add_outcomes_change_nothing(cli, case, reason):
    argv = list(ADD)
    held = None
    if case in ("cancelled", "timed_out"):
        cli.login_results.append(LoginDialogResult(case))
    elif case == "locked":
        cli.login_results.append(_saved())
        cli.signer.fail_with = UnlockError("cancelled")
    elif case == "exists_before":
        argv = ["dialog", "add", "example", "--name=X", "--origin=https://x.example.test"]
    elif case == "exists_after":
        cli.login_results.append(_saved())
        cli.before_login = lambda: _plant_forum(cli)
    elif case == "busy":
        held = _block_with_lock(cli)
    elif case == "no_vault":
        _remove_store(cli)
    before = cli.store_path.read_bytes() if cli.store_path.exists() else None

    try:
        code = main(argv, cli.context())
    finally:
        if held is not None:
            held.__exit__(None, None, None)

    assert code == 1
    assert json.loads(cli.output[-1])["reason"] == reason
    assert len(cli.output) == 1 and len(_audit(cli)) == 1
    assert _audit(cli)[0]["result"] == reason
    if case == "exists_after":
        # Only the planted record is there; the window's values were never sealed.
        assert load_vault(cli.store_path).find("forum").meta.name == "Other"
        assert cli.open_login("forum") == ("u", "p")
    elif before is not None:
        assert cli.store_path.read_bytes() == before
    assert NEW_PASSWORD not in "\n".join(cli.output)


def _plant_forum(cli) -> None:
    """Add the same id to the store 'meanwhile' (as a second window would)."""

    async def plant() -> None:
        data = load_vault(cli.store_path)
        meta = CredentialMeta("forum", "Other", ("https://o.example.test",), "", DEFAULT_POLICY)
        async with unlocked_dek(data.header, HelloUnlocker(cli.signer)) as dek:
            record = seal_credential(dek, data.header, meta, "u", "p")
        save_vault(cli.store_path, data.with_record(record))

    asyncio.run(plant())


@pytest.mark.parametrize(
    "argv",
    [
        ["dialog", "add", "Bad Id", "--name=X", "--origin=https://x.test"],
        ["dialog", "add", "x\n", "--name=X", "--origin=https://x.test"],  # `$` matched before \n
        ["dialog", "add", "x", "--name=X", "--origin=http://x.test"],
        ["dialog", "add", "x", "--name=X", "--origin=https://u@x.test"],
        ["dialog", "add", "x", "--name=Fo‮o", "--origin=https://x.test"],
        [
            "dialog",
            "add",
            "x",
            "--name=X",
            "--origin=https://x.test",
            "--confirm=never",
            "--via=agent",
        ],
    ],
)
def test_invalid_requests_show_no_window(cli, argv):
    before = cli.store_path.read_bytes()

    assert main(argv, cli.context()) == 1

    assert json.loads(cli.output[-1])["reason"] == "invalid"
    assert cli.login_requests == [] and cli.store_path.read_bytes() == before


@pytest.mark.parametrize(
    ("origin", "warning"),
    [("https://github.com", None), ("https://outlook.live.com", "email")],
)
def test_window_gets_the_excluded_kind_warning(cli, origin, warning):
    cli.login_results.append(LoginDialogResult("cancelled"))

    main(["dialog", "add", "acct", "--name=Acct", f"--origin={origin}"], cli.context())

    assert cli.login_requests[0].warning == warning
