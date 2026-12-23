"""Shared fixtures: a made-up checkout and home in a temp folder, and the real restic if any."""

import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from signal_backup.config import load_settings
from signal_backup.engine import Restic
from signal_backup.key import save_key
from signal_backup.parts import find_parts
from signal_backup.paths import HOME_VARIABLE, REPO_ROOT_VARIABLE, BackupPaths, default_paths
from signal_backup.staging import build_staging

TEST_KEY = "A" * 32


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> BackupPaths:
    """A throwaway checkout (the only repo root) and home; the real ones are never touched."""
    root = tmp_path / "code" / "Signal"
    home = tmp_path / "home"
    for folder in (root / "tools" / "backup", home / ".claude"):
        folder.mkdir(parents=True)
    monkeypatch.setenv(REPO_ROOT_VARIABLE, str(root))
    monkeypatch.setenv(HOME_VARIABLE, str(home))
    return default_paths()


@pytest.fixture
def stage(paths: BackupPaths):
    """Call to build staging for the made-up PC as it is now."""

    def build():
        settings = load_settings(paths)
        parts = find_parts(paths, settings)
        return build_staging(paths, settings, parts, datetime.now().astimezone())

    return build


@pytest.fixture
def restic_binary() -> Path:
    """$SIGNAL_TEST_RESTIC or the restic on PATH; the test is skipped without one."""
    found = os.environ.get("SIGNAL_TEST_RESTIC") or shutil.which("restic")
    if not found:
        pytest.skip("no restic installed")
    return Path(found)


@pytest.fixture
def restic(restic_binary: Path, paths: BackupPaths) -> Restic:
    """A fresh repo with a throwaway key."""
    save_key(paths, TEST_KEY)
    engine = Restic(restic_binary, paths.repo, paths.key_file, sleep=lambda seconds: None)
    engine.init()
    return engine
