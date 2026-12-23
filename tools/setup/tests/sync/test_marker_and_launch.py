"""The stale-venv hint, the install step's marker, and the `--no-sync` drift guard."""

import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_setup import progress, registry
from signal_setup.steps import LogAsker, run
from signal_setup.sync import behind_hint, marker

REPO = Path(__file__).resolve().parents[4]
LOCK = b"lock"


def _tool(root: Path, marker_text: str | None) -> None:
    project = root / "tools" / "mail"
    (project / ".venv").mkdir(parents=True)
    (project / "uv.lock").write_bytes(LOCK)
    if marker_text is not None:
        (project / marker.MARKER_RELATIVE).write_text(marker_text)


@pytest.mark.parametrize(
    ("marker_text", "hint"),
    [
        (hashlib.sha256(LOCK).hexdigest(), None),
        ("old", "venv behind uv.lock: run `setup sync mail`"),
        (None, None),
    ],
    ids=["matches", "differs", "missing"],
)
def test_status_hint_only_when_the_marker_differs(tmp_path, marker_text, hint):
    _tool(tmp_path, marker_text)

    assert behind_hint(tmp_path, "mail") == hint


def test_a_finished_uv_sync_install_step_writes_the_marker(tmp_path, monkeypatch):
    _tool(tmp_path, "old")
    monkeypatch.setattr(run.shutil, "which", lambda name: name)
    # A fake uv that succeeds (the real step runs `uv sync --project tools/mail --frozen`).
    monkeypatch.setattr(run.subprocess, "run", lambda argv, cwd, **_: SimpleNamespace(returncode=0))
    mail = registry.by_id("mail")

    status = run.run_step(tmp_path, mail, mail.step("install"), progress.load(tmp_path), LogAsker())

    assert status == progress.DONE
    assert behind_hint(tmp_path, "mail") is None


def test_every_frozen_uv_run_launch_also_has_no_sync():
    example = json.loads((REPO / ".mcp.example.json").read_text())["mcpServers"]
    launches = [" ".join(server["args"]) for server in example.values()]
    launches += [
        line
        for name in ("setup.ps1", "setup.sh")
        for line in (REPO / name).read_text().splitlines()
        if "uv run" in line
    ]
    for launch in launches:
        # each `--frozen` is followed at once by `--no-sync` (the outer mcpshim and the inner)
        assert len(re.findall(r"--frozen", launch)) == len(
            re.findall(r"--frozen --no-sync", launch)
        )
        assert "--frozen" in launch
