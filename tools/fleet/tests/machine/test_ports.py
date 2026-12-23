"""Where the proof looks for a sessions daemon."""

import pytest
from support.fake_machine import make_paths

from signal_fleet.machine import proof


@pytest.mark.parametrize("system, ports", [("linux", {8766, 9100}), ("win32", {9100})])
def test_the_default_port_is_also_checked_on_linux(tmp_path, monkeypatch, system, ports):
    paths = make_paths(tmp_path)
    (paths.repo_root / ".env").write_text("SESSIONS_DAEMON_PORT=9100\n")
    monkeypatch.delenv("SESSIONS_DAEMON_PORT", raising=False)
    monkeypatch.setattr(proof.sys, "platform", system)

    assert proof.sessions_ports(paths) == ports
