"""`vault dialog password`: re-seals one login with the typed password, no secret printed."""

import asyncio
import dataclasses
import json

import pytest

from vault.cli.main import main
from vault.crypto import ScryptParams
from vault.dialogs.requests import LoginDialogResult
from vault.secret import Secret
from vault.store import (
    DEFAULT_POLICY,
    CredentialMeta,
    create_vault_data,
    load_vault,
    open_credential,
    save_vault,
    seal_credential,
    unlocked_dek,
)
from vault.unlock.login_passphrase import RETRY_MESSAGE, LoginPassphraseUnlocker

USERNAME = "owner@example.test"  # the fixture store's login

NEW_PASSWORD = "Brand-New-Pa55!"


@pytest.mark.parametrize(
    ("new_username", "kept_username", "hint"),
    [
        (None, USERNAME, "o***@example.test"),
        ("new@example.test", "new@example.test", "n***@example.test"),
    ],
)
def test_password_change_reseals_one_login(cli, new_username, kept_username, hint):
    username = None if new_username is None else Secret(new_username)
    cli.login_results.append(LoginDialogResult("saved", username, Secret(NEW_PASSWORD)))

    code = main(["dialog", "password", "example", "--via=page"], cli.context())

    assert code == 0
    assert json.loads(cli.output[-1])["reason"] == "password_changed"
    assert cli.open_login("example") == (kept_username, NEW_PASSWORD)
    assert load_vault(cli.store_path).find("example").meta.username_hint == hint
    (request,) = cli.login_requests
    assert request.mode == "password" and request.username_hint == "o***@example.test"
    audit = json.loads(cli.audit_path.read_text("utf-8").splitlines()[-1])
    assert (audit["event"], audit["result"], audit["via"]) == (
        "password",
        "password_changed",
        "page",
    )
    assert NEW_PASSWORD not in cli.audit_path.read_text("utf-8")


RIGHT = b"right horse battery staple"
WRONG = b"wrong horse battery staple"


class _NoCache:
    """A keyring that holds nothing, so every unlock asks."""

    def get(self, challenge):
        return None

    def put(self, challenge, kek):
        pass


def _linux_unlocker(typed: list, shown: list) -> LoginPassphraseUnlocker:
    """An unlocker whose window answers with the next of `typed` (None: cancelled)."""

    async def prompt(request):
        shown.append(request.message)
        answer = typed.pop(0)
        return None if answer is None else bytearray(answer)

    return LoginPassphraseUnlocker(prompt, ScryptParams(n=2**14), _NoCache())


async def _make_passphrase_vault(path) -> None:
    """Replace the store with a Linux passphrase vault holding the "example" login."""
    unlocker = _linux_unlocker([RIGHT, RIGHT], [])
    data = await create_vault_data(unlocker)
    meta = CredentialMeta("example", "Example", ("https://a.example.test",), "", DEFAULT_POLICY)
    async with unlocked_dek(data.header, unlocker) as dek:
        record = seal_credential(dek, data.header, meta, USERNAME, "old-password")
    save_vault(path, data.with_record(record))


async def _password(path) -> str:
    data = load_vault(path)
    async with unlocked_dek(data.header, _linux_unlocker([RIGHT], [])) as dek:
        return open_credential(dek, data.header, data.records[0]).password.reveal()


@pytest.mark.parametrize(
    ("typed", "asked", "reason"),
    [
        ([WRONG, RIGHT], 2, "password_changed"),
        ([WRONG, WRONG, WRONG, RIGHT], 3, "locked"),
        ([WRONG, None, RIGHT], 2, "locked"),
    ],
    ids=["wrong-then-right", "three-wrong", "wrong-then-cancel"],
)
def test_a_mistyped_passphrase_is_asked_again(cli, typed, asked, reason):
    asyncio.run(_make_passphrase_vault(cli.store_path))
    cli.login_results.append(LoginDialogResult("saved", None, Secret(NEW_PASSWORD)))
    before = cli.store_path.read_bytes()
    shown: list[str] = []
    context = dataclasses.replace(
        cli.context(), unlocker_for=lambda _provider: _linux_unlocker(list(typed), shown)
    )

    main(["dialog", "password", "example"], context)

    assert json.loads(cli.output[-1])["reason"] == reason
    assert len(shown) == asked and shown[1:] == [RETRY_MESSAGE] * (asked - 1)
    if reason == "locked":
        assert cli.store_path.read_bytes() == before
    else:
        assert asyncio.run(_password(cli.store_path)) == NEW_PASSWORD
