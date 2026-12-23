"""Test setup: a config pointing at the fake gmcli (with its own hash), scenarios, state paths."""

import hashlib
import json
import sys
from pathlib import Path

import pytest
from signal_brief import BriefPaths

from rcs_tool.config import DaemonSettings, EngineSettings, OwnerSettings, RcsConfig, StatePaths

FAKE_GMCLI = Path(__file__).with_name("fake_gmcli.py")
FIXTURES = Path(__file__).parents[1] / "fixtures"
FAKE_TIMEOUT_S = 10.0
# The owner's own numbers in tests (two, so both are checked).
OWN_NUMBERS = ("+15555550100", "+15555550101")


def fake_config(
    timeout_s: float = FAKE_TIMEOUT_S, sha256: str = "", owner: OwnerSettings | None = None
) -> RcsConfig:
    """A config whose engine is the fake gmcli, hashed like the real one would be."""
    digest = sha256 or hashlib.sha256(FAKE_GMCLI.read_bytes()).hexdigest()
    engine = EngineSettings(
        command=(sys.executable, str(FAKE_GMCLI)), sha256=digest, timeout_s=timeout_s
    )
    owner = owner or OwnerSettings(numbers=OWN_NUMBERS)
    return RcsConfig(engine=engine, daemon=DaemonSettings(), owner=owner)


def set_owner_channel(paths: StatePaths, conversation_id: str) -> None:
    """Store an owner channel directly, as `rcs owner set-channel` would."""
    paths.owner.write_text(json.dumps({"channel_id": conversation_id}), encoding="utf-8")


def make_paths(tmp_path: Path, paired: bool = True) -> StatePaths:
    """A temp state folder; `paired` puts a placeholder session.json in the store."""
    paths = StatePaths(tmp_path / "state")
    paths.store.mkdir(parents=True)
    if paired:
        paths.session.write_text("{}", encoding="utf-8")
    return paths


def make_brief_paths(tmp_path: Path) -> BriefPaths:
    """A temp brief state folder."""
    return BriefPaths(tmp_path / "brief", tmp_path / "sleep-state.json")


def fixture(name: str) -> dict:
    """A response that prints a recorded fixture file from tests/fixtures/."""
    return {"stdout_file": str(FIXTURES / name)}


class FakeGmcli:
    """One test's fake gmcli scenario: its responses and the command lines it received."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, responses: dict) -> None:
        """Write the scenario and point FAKE_GMCLI_SCENARIO at it (subprocesses inherit it)."""
        self.log = tmp_path / "fake-gmcli-calls.jsonl"
        scenario = tmp_path / "fake-gmcli-scenario.json"
        scenario.write_text(json.dumps({"log": str(self.log), "responses": responses}))
        monkeypatch.setenv("FAKE_GMCLI_SCENARIO", str(scenario))

    def calls(self) -> list[list[str]]:
        """Every argv (without the program) the fake received, in order."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


def no_cli(argv) -> str:
    """A fast-path runner for loop tests that send no fast commands: running one is a bug."""
    raise AssertionError(f"a test ran a fast-path CLI: {argv[:6]}")
