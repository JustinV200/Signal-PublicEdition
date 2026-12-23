"""store.json writes: a crash leaves the old store whole, and on Linux only the owner can read."""

import os
import stat
import sys

import pytest

from vault.audit import EVENT_INIT, AuditLog
from vault.cli.lock import dialog_lock
from vault.store import create_vault_data, load_vault, save_vault, vault_file
from vault.unlock.hello import HelloUnlocker


@pytest.fixture
def stored(tmp_path, make_store):
    """A saved vault in its own folder: (path, its bytes)."""
    path = tmp_path / "data" / "store.json"
    make_store(path)
    return path, path.read_bytes()


@pytest.mark.parametrize("step", ["write", "fsync", "replace"])
def test_a_crash_while_saving_keeps_the_old_store(stored, monkeypatch, step):
    path, before = stored
    data = load_vault(path).without_record("example")

    def boom(*_args, **_kwargs):
        raise OSError("crash")

    if step == "write":
        # A lone surrogate fails in the middle of writing, after the file was opened.
        monkeypatch.setattr(vault_file, "vault_to_json", lambda _data: "x" * 100_000 + "\ud800")
    else:
        monkeypatch.setattr(os, step, boom)

    with pytest.raises((OSError, UnicodeEncodeError)):
        save_vault(path, data)

    assert path.read_bytes() == before
    assert load_vault(path).find("example") is not None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")
@pytest.mark.asyncio
async def test_folder_and_files_are_private_whatever_the_umask(tmp_path, fill_env):
    folder = tmp_path / "loose"
    folder.mkdir(mode=0o777)
    stale = folder / "store.json.tmp"
    stale.write_text("old")
    stale.chmod(0o666)
    previous = os.umask(0)
    try:
        data = await create_vault_data(HelloUnlocker(fill_env.signer))
        save_vault(folder / "store.json", data)
        AuditLog(folder / "audit.jsonl").record(EVENT_INIT, "", "ok")
        with dialog_lock(folder / "dialog.lock"):
            pass
    finally:
        os.umask(previous)

    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    modes = {p.name: stat.S_IMODE(p.stat().st_mode) for p in folder.iterdir()}
    assert modes == {"store.json": 0o600, "audit.jsonl": 0o600, "dialog.lock": 0o600}
