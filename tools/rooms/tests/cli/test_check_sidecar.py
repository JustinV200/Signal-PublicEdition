"""`rooms check` catches a sidecar that is there but can't run (no execute bit)."""

import json

from signal_rooms.cli import main
from signal_rooms.cli.commands import check
from signal_rooms.paths import SIDECAR_ENV


def test_check_names_a_sidecar_that_cannot_run(tmp_path, monkeypatch, capsys):
    sidecar = tmp_path / "signal-iroh-sidecar"
    sidecar.write_bytes(b"")
    monkeypatch.setenv(SIDECAR_ENV, str(sidecar))
    monkeypatch.setattr(check.os, "access", lambda *_: False)
    monkeypatch.setattr(check, "has_identity", lambda _: True)
    monkeypatch.setattr(check, "_daemon_running", lambda: True)

    assert main(["check"]) == 1
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert f"chmod +x {sidecar}" in json.loads(last)["fix"]
