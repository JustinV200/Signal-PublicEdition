"""Public API wiring: list_credentials reads the default store and exposes hints only."""

import pytest

from vault import AddResult, list_credentials, request_login_add
from vault.dialogs.reply import DialogReply
from vault.paths import DATA_DIR_NAME, STORE_FILE_NAME


@pytest.mark.asyncio
async def test_list_credentials_shows_a_hint_not_the_username(tmp_path, monkeypatch, fill_env):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / DATA_DIR_NAME).mkdir()
    fill_env.store_path.replace(tmp_path / DATA_DIR_NAME / STORE_FILE_NAME)

    (info,) = list_credentials()

    assert info.id == fill_env.credential_id
    assert info.username_hint == "o***@example.test"
    assert fill_env.username not in repr(info)


@pytest.mark.asyncio
async def test_request_login_add_asks_as_the_agent(monkeypatch):
    seen = []

    async def fake_child(args):
        seen.append(list(args))
        return DialogReply("added", "gh", "GitHub")

    monkeypatch.setattr("vault.api.run_dialog_child", fake_child)

    result = await request_login_add("gh", "GitHub", "https://github.com")

    assert seen == [["add", "gh", "--name=GitHub", "--origin=https://github.com", "--via=agent"]]
    assert result == AddResult(True, "added", "gh")
