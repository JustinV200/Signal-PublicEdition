"""The restart helper's sync step with a fake `uv` on a tmp root, so nothing runs."""

import hashlib

import pytest

from signal_console.updates.restart import helper


@pytest.mark.parametrize(
    ("uv_path", "exit_code", "is_marked"),
    [("/bin/uv", 0, True), ("/bin/uv", 1, False), (None, 0, False)],
)
def test_sync_marks_the_venv_only_after_a_clean_uv_sync(
    tmp_path, monkeypatch, uv_path, exit_code, is_marked
):
    # Calls private `_sync_console` on purpose: `main()` is port-waiting and spawning glue.
    (tmp_path / "uv.lock").write_text("lock")
    (tmp_path / ".venv").mkdir()
    monkeypatch.setattr(helper, "TOOL_ROOT", tmp_path)
    monkeypatch.setattr(helper.shutil, "which", lambda name: uv_path)

    class FakeUv:
        def __init__(self, argv, cwd):
            self.pid = 0

        def wait(self, timeout):
            return exit_code

    monkeypatch.setattr(helper.subprocess, "Popen", FakeUv)

    helper._sync_console()

    marker = tmp_path / ".venv" / "signal-synced"
    assert marker.exists() is is_marked
    if is_marked:
        assert marker.read_text() == hashlib.sha256(b"lock").hexdigest()
