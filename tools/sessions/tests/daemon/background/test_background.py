"""Background service discovery: every module's start(bus, manager) runs; one without is refused."""

import importlib
from pathlib import Path

import pytest

from claude_sessions.daemon.background import (
    BackgroundServiceError,
    start_services,
    stop_services,
)

_SERVICE = (
    "import asyncio\n"
    "STARTED = []\n"
    "def start(bus, manager):\n"
    "    STARTED.append((bus, manager))\n"
    "    return asyncio.create_task(asyncio.sleep(60))\n"
)


def _package(root: Path, files: dict[str, str]):
    """Write and import a package named after root, holding the given modules."""
    name = f"fake_services_{root.name}"
    (root / name).mkdir()
    (root / name / "__init__.py").write_text("")
    for file_name, text in files.items():
        (root / name / file_name).write_text(text)
    return importlib.import_module(name)


@pytest.mark.asyncio
async def test_every_service_is_started_and_its_task_stopped(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(tmp_path))
    package = _package(tmp_path, {"watcher.py": _SERVICE})

    tasks = start_services("bus", "manager", package)

    assert importlib.import_module(f"{package.__name__}.watcher").STARTED == [("bus", "manager")]
    await stop_services(tasks)
    assert len(tasks) == 1 and tasks[0].cancelled()


def test_a_module_without_start_is_refused(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(tmp_path))
    package = _package(tmp_path, {"broken.py": "VALUE = 1\n"})

    with pytest.raises(BackgroundServiceError, match="has no start"):
        start_services("bus", "manager", package)
