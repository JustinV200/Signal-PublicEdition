"""The two-PC half of the proof harness: the agent's folder limit and RemoteInstall's surface.

No ssh and no daemons run here.
"""

import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "room_proof"))

from proof_install import Install  # noqa: E402
from remote.install import RemoteInstall  # noqa: E402
from remote.ops.files import Root  # noqa: E402
from remote.path import RemotePath  # noqa: E402
from remote.pipe import Pipe  # noqa: E402

from signal_rooms.sidecar import SidecarError  # noqa: E402


@pytest.mark.parametrize(
    "op, args",
    [
        ("read", ()),
        ("write", (b"x",)),
        ("unlink", ()),
        ("mkdir", (True, True)),
        ("glob", ("*",)),
    ],
)
@pytest.mark.parametrize("outside", ["..", "../secret", "elsewhere"])
def test_agent_file_ops_stay_in_its_folder(tmp_path, op, args, outside):
    (tmp_path / "secret").write_text("keep")
    root = Root(tmp_path / "root")
    root.folder.mkdir()
    target = tmp_path / "secret" if outside == "elsewhere" else root.folder / outside
    with pytest.raises(PermissionError):
        root.ops()[op](target, *args)
    assert (tmp_path / "secret").read_text() == "keep"


def test_remote_install_has_every_public_name_of_install(tmp_path):
    local = Install(tmp_path, "node")
    remote = RemoteInstall(RemotePath(None, "/x/state"), "node", RemotePath(None, "/x/home"))
    missing = {n for n in dir(local) if not n.startswith("_")} - set(dir(remote))
    assert not missing


def test_a_remote_sidecar_error_arrives_as_one():
    """Pairing retries on SidecarError, so any other type would fail a dial that only needs time."""
    reply = json.dumps({"error": "not found", "kind": "SidecarError", "status": 502})
    pipe = Pipe([sys.executable, "-c", f"input(); print({reply!r})"])
    try:
        with pytest.raises(SidecarError) as raised:
            pipe.call("rendezvous_dial")
    finally:
        pipe.close()
    assert raised.value.status == 502
