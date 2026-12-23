"""`vault policy` re-seals the record: the new policy verifies, and a hand edit would not."""

import asyncio
import json

import pytest

from vault.cli.commands import policy_cmd
from vault.cli.main import main
from vault.store import load_vault, open_credential, unlocked_dek
from vault.unlock.hello import HelloUnlocker


async def _password(cli) -> str:
    data = load_vault(cli.store_path)
    async with unlocked_dek(data.header, HelloUnlocker(cli.signer)) as dek:
        return open_credential(dek, data.header, data.records[0]).password.reveal()


def test_policy_sets_confirm_and_keeps_the_record_openable(cli, monkeypatch):
    monkeypatch.setattr(policy_cmd, "ASKS_BEFORE_LOOSENING", False)
    assert main(["policy", "example", "--confirm", "never"], cli.context()) == 0

    saved = json.loads(cli.store_path.read_text(encoding="utf-8"))["credentials"][0]
    assert saved["policy"] == {"confirm": "never"}
    assert asyncio.run(_password(cli))
    assert main(["policy", "nope", "--confirm", "always"], cli.context()) == 2


@pytest.mark.parametrize("allow", [True, False])
def test_loosening_to_never_asks_first_where_the_key_is_cached(cli, monkeypatch, allow):
    monkeypatch.setattr(policy_cmd, "ASKS_BEFORE_LOOSENING", True)
    cli.owner_answers = [allow]
    before = cli.store_path.read_bytes()

    code = main(["policy", "example", "--confirm", "never"], cli.context())

    assert len(cli.owner_asks) == 1
    if allow:
        assert code == 0
        assert load_vault(cli.store_path).find("example").meta.policy == {"confirm": "never"}
    else:
        assert code == 1
        assert cli.store_path.read_bytes() == before
    # Tightening never asks.
    assert main(["policy", "example", "--confirm", "always"], cli.context()) == 0
    assert len(cli.owner_asks) == 1
