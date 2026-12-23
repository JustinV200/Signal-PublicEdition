"""The room-proof harness: the hung-sidecar kill, the cluster layout and the runner's verdict.

No daemons or sidecars run here (sleeper processes and scenario stubs stand in).
"""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "room_proof"))

import proof_install  # noqa: E402
import runner  # noqa: E402
from installs import Cluster, ProofOptions  # noqa: E402
from processes import is_alive, kill_if_hung, process_image  # noqa: E402
from proof_install import Install  # noqa: E402

from signal_rooms.paths import ROOMS_HOME_ENV, STATE_DIR_ENV  # noqa: E402


@pytest.fixture
def sleeper():
    """A python process that sleeps for two minutes; always killed afterwards."""
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        yield process
    finally:
        process.kill()
        process.wait()


def test_hung_sidecar_is_killed_on_stop(sleeper, tmp_path, monkeypatch):
    """M3 leftover: stop() used to wait 10 s for a hung sidecar and leave it running."""
    (tmp_path / "sidecar.json").write_text(json.dumps({"pid": sleeper.pid}))
    # The image the OS reports: on Linux a venv's `python` link runs as `python3.12`.
    image = process_image(sleeper.pid) or Path(sys.executable).name
    monkeypatch.setattr(proof_install, "SIDECAR_IMAGE", image)
    # We are its parent: unreaped, a killed child stays a zombie that still looks alive.
    # (A real sidecar's parent is the daemon, gone by then, so init reaps it.)
    threading.Thread(target=sleeper.wait, daemon=True).start()
    monkeypatch.setattr(proof_install, "STOP_WAIT_S", 0.5)
    assert Install(tmp_path, "0" * 64).stop() is True
    assert not is_alive(sleeper.pid)


def test_kill_if_hung_spares_other_images(sleeper):
    """A pid whose image isn't the sidecar's (pid reuse) is never killed."""
    assert kill_if_hung(sleeper.pid, "signal-iroh-sidecar-not-this", 0.2) is False
    assert is_alive(sleeper.pid)


def test_cluster_installs_are_separate(tmp_path):
    cluster = Cluster.create(
        tmp_path, ["a", "b", "c"], ProofOptions(relay_url="https://relay.example.com")
    )
    installs = list(cluster.installs.values())
    assert len({i.state_dir for i in installs}) == 3
    assert len({i.rooms_home for i in installs}) == 3
    assert len({i.node_id for i in installs}) == 3
    for install in installs:
        env = install.env()
        assert env[STATE_DIR_ENV] == str(install.state_dir)
        assert env[ROOMS_HOME_ENV] == str(install.rooms_home)
        relays = json.loads((install.state_dir / "relays.json").read_text())
        assert relays["mode"] == "custom" and relays["urls"] == ["https://relay.example.com"]


def test_runner_table_and_exit_code(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(runner, "find_sidecar", lambda: Path("sidecar"))
    # pytest itself must not go into the kill-on-close job.
    monkeypatch.setattr(runner, "kill_children_with_me", lambda: True)
    scenarios = tmp_path / "scenarios"
    scenarios.mkdir()
    for name, verdict in (("good", True), ("bad", False)):
        body = f'INSTALLS = ()\n\ndef run(cluster):\n    return [({verdict}, "x")]\n'
        (scenarios / f"scenario_{name}.py").write_text(body)
    assert runner.main(["good"], scenarios_dir=scenarios) == 0
    assert runner.main(["--all"], scenarios_dir=scenarios) == 1
    out = capsys.readouterr().out
    assert "good" in out and "bad" in out and "SOME CHECKS FAILED" in out
