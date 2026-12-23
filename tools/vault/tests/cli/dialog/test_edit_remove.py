"""`vault dialog edit` and `remove`: nothing changes unless the owner allows, then Hello re-keys."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from vault.cli.main import main
from vault.store import load_vault, remove_and_rotate, replace_secrets, save_vault
from vault.unlock.hello import HelloUnlocker

USERNAME = "owner@example.test"  # the fixture store's login
PASSWORD = "S3cret-Pa55word!"

EDIT = [
    "dialog",
    "edit",
    "example",
    "--name=Example Two",
    "--origin=https://login.example.test",
    "--confirm=never",
    "--via=page",
]


@pytest.mark.parametrize("allow", [True, False])
def test_edit_applies_only_after_allow(cli, allow):
    cli.owner_answers.append(allow)
    before = cli.store_path.read_bytes()

    code = main(EDIT, cli.context())

    reply = json.loads(cli.output[-1])
    ((_title, message),) = cli.owner_asks
    assert "Sites:" in message and "→" in message and "without asking" in message
    audit = json.loads(cli.audit_path.read_text("utf-8").splitlines()[-1])
    if allow:
        meta = load_vault(cli.store_path).find("example").meta
        assert (code, reply["reason"]) == (0, "edited")
        assert (meta.name, meta.origins) == ("Example Two", ("https://login.example.test",))
        assert meta.policy == {"confirm": "never"}
        assert cli.open_login("example") == (USERNAME, PASSWORD)
        assert (audit["event"], audit["result"]) == ("edit", "edited")
    else:
        assert (code, reply["reason"]) == (1, "denied")
        assert cli.store_path.read_bytes() == before


def test_edit_with_no_change_asks_nothing(cli):
    meta = load_vault(cli.store_path).find("example").meta
    argv = ["dialog", "edit", "example", f"--name={meta.name}", "--confirm=always"]
    argv += [f"--origin={origin}" for origin in meta.origins]

    assert main(argv, cli.context()) == 1

    assert json.loads(cli.output[-1])["reason"] == "unchanged"
    assert cli.owner_asks == []


@pytest.mark.parametrize("allow", [True, False])
def test_remove_applies_only_after_allow(cli, allow):
    cli.owner_answers.append(allow)
    before = cli.store_path.read_bytes()

    code = main(["dialog", "remove", "example"], cli.context())

    reply = json.loads(cli.output[-1])
    if allow:
        assert (code, reply["reason"]) == (0, "removed")
        assert load_vault(cli.store_path).find("example") is None
    else:
        assert (code, reply["reason"]) == (1, "denied")
        assert cli.store_path.read_bytes() == before


def _change_store_meanwhile(cli, change: str) -> None:
    """Change the store the way a second terminal would, while the Allow dialog is open."""

    async def run() -> None:
        data = load_vault(cli.store_path)
        unlocker = HelloUnlocker(cli.signer)
        if change == "hint":
            data = await replace_secrets(data, "example", unlocker, PASSWORD, "new@example.test")
        else:
            data = await remove_and_rotate(data, "example", unlocker)
        save_vault(cli.store_path, data)

    # The command's own loop is running here, so run the change on another thread's loop.
    with ThreadPoolExecutor(1) as pool:
        pool.submit(asyncio.run, run()).result()


@pytest.mark.parametrize("change", ["hint", "removed"])
def test_edit_uses_the_record_as_it_is_after_allow(cli, change):
    cli.owner_answers.append(True)
    after_change: list[bytes] = []

    def meanwhile() -> None:
        _change_store_meanwhile(cli, change)
        after_change.append(cli.store_path.read_bytes())

    cli.before_ask = meanwhile

    code = main(EDIT, cli.context())

    reply = json.loads(cli.output[-1])
    if change == "hint":
        meta = load_vault(cli.store_path).find("example").meta
        assert (code, reply["reason"]) == (0, "edited")
        assert meta.username_hint == "n***@example.test" and meta.name == "Example Two"
        assert cli.open_login("example") == ("new@example.test", PASSWORD)
    else:
        assert (code, reply["reason"]) == (1, "not_found")
        assert load_vault(cli.store_path).find("example") is None
        assert cli.store_path.read_bytes() == after_change[0]  # the edit wrote nothing
