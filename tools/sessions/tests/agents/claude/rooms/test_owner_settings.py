"""The owner's guards a room session carries over: read, made absolute, or refused."""

import json
import re
from pathlib import Path

import pytest

from claude_sessions.agents.claude.options import flag_settings
from claude_sessions.agents.claude.rooms import OwnerSettings, read_owner_settings


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The owner's Claude config folder."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        '{"permissions": []}',
        '{"permissions": {"deny": "Bash"}}',
        '{"sandbox": true}',
        '{"sandbox": {"filesystem": {"denyRead": "x"}}}',
        '{"sandbox": {"filesystem": {"denyRead": [["a", "b"]]}}}',
        '{"sandbox": {"filesystem": {"denyRead": [[]]}}}',
        '{"sandbox": {"filesystem": {"deny": [{"access": "write"}]}}}',
        '{"sandbox": {"credentials": []}}',
        '{"sandbox": {"credentials": {"files": {}}}}',
        '{"sandbox": {"credentials": {"files": [{"mode": "deny"}]}}}',
        '{"sandbox": {"credentials": {"envVars": ["GH_TOKEN"]}}}',
        '{"availableModels": "opus"}',
    ],
)
def test_malformed_settings_are_refused(folder: Path, text: str) -> None:
    (folder / "settings.json").write_text(text)
    with pytest.raises(ValueError, match=r"settings\.json"):
        read_owner_settings()


def test_blank_settings_count_as_none(folder: Path) -> None:
    """Claude Code accepts an empty file, so it mustn't stop every room."""
    (folder / "settings.json").write_text(" \n")
    assert read_owner_settings() == OwnerSettings()


@pytest.mark.parametrize(
    ("rule", "carried"),
    [
        ("Read(/private/**)", "Read(/{base}/private/**)"),  # Relative to the config folder.
        ("Read(//c/x)", "Read(//c/x)"),
        ("Edit(~/x)", "Edit(~/x)"),
        ("Read(x.txt)", "Read(x.txt)"),
        ("Bash(/usr/bin/rm *)", "Bash(/usr/bin/rm *)"),  # A command, not a path.
    ],
)
def test_rules_relative_to_the_config_folder_become_absolute(
    folder: Path, rule: str, carried: str
) -> None:
    (folder / "settings.json").write_text(json.dumps({"permissions": {"deny": [rule]}}))
    # The CLI's form of a drive path: C:\x is /c/x.
    base = re.sub(r"^([A-Za-z]):", lambda drive: "/" + drive[1].lower(), folder.as_posix())
    assert read_owner_settings().deny == [carried.format(base=base)]


def test_sandbox_carries_only_known_keys_and_never_asks(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    files = {
        "denyRead": ["./logs", "~/.ssh", "/etc"],
        "deny": ["a", {"path": "b", "access": "write"}, {"path": ["c", "~/d"]}],
        "ask": ["e", {"path": "f", "access": "write", "yesLasts": "session"}],
        "allowWrite": ["~/out"],
        "disabled": True,
    }
    # A mask lets the shell use the real credential through the CLI's proxy.
    mask = {"mode": "mask", "injectHosts": ["api.github.com"]}
    credentials = {
        "files": [{"path": "keys/a", "mode": "deny"}, {"path": "~/b", **mask}],
        "envVars": [{"name": "GH_TOKEN", **mask}],
        "awsPairs": [],
        "preset": "none",
    }
    sandbox = {
        "enabled": True,
        "failIfUnavailable": True,
        "autoAllowBashIfSandboxed": True,
        "filesystem": files,
        "credentials": credentials,
        "limits": "all",
        "network": {
            "covers": "everything",
            "allowedDomains": ["ok.com"],
            "deniedDomains": ["x.com"],
            "deny": ["y.com"],
            "ask": ["z.com", {"domain": "w.com", "access": "write", "yesCovers": "/a"}],
            "strictAllowlist": False,
            "allowUnixSockets": ["/run/docker.sock"],
            "trustGitOverSsh": ["github.com:22"],
        },
        # Ways out of the sandbox, and a key we don't know.
        "allowUnsandboxedCommands": True,
        "excludedCommands": ["docker *"],
        "enableWeakerNestedSandbox": True,
        "openSomethingNew": "its value",
    }
    (folder / "settings.json").write_text(json.dumps({"sandbox": sandbox}))

    carried = json.loads(flag_settings((), is_room=True))["sandbox"]

    parts = {"filesystem", "credentials"}
    assert {name: carried[name] for name in carried.keys() - parts} == {
        "enabled": True,
        "failIfUnavailable": True,
        "autoAllowBashIfSandboxed": False,
        "allowUnsandboxedCommands": False,
        "limits": "all",
        "network": {
            "covers": "everything",
            "allowedDomains": ["ok.com"],
            "deniedDomains": ["x.com"],
            "deny": ["y.com", "z.com", {"domain": "w.com", "access": "write"}],
            "strictAllowlist": True,
        },
    }
    base = folder.as_posix()
    assert carried["filesystem"] == {
        "denyRead": [f"{base}/logs", "~/.ssh", "/etc"],
        "deny": [
            f"{base}/a",
            {"path": [f"{base}/b"], "access": "write"},
            {"path": [f"{base}/c", "~/d"]},
            f"{base}/e",
            {"path": [f"{base}/f"], "access": "write"},
        ],
        "allowWrite": ["~/out"],
    }
    assert carried["credentials"] == {
        "files": [
            {"path": f"{folder.as_posix()}/keys/a", "mode": "deny"},
            {"path": "~/b", "mode": "deny"},
        ],
        "envVars": [{"name": "GH_TOKEN", "mode": "deny"}],
    }
    dropped = ("openSomethingNew", "excludedCommands", "network.trustGitOverSsh")
    assert all(f"sandbox.{name}" in caplog.text for name in dropped)
    assert "its value" not in caplog.text


@pytest.mark.parametrize(
    "network",
    [
        None,
        {"strictAllowlist": False},
        # Their own proxy would replace the one that checks the list.
        {"httpProxyPort": 8080, "allowedDomains": ["*"], "allow": ["a.com"]},
    ],
)
def test_a_room_sandbox_without_a_usable_allow_list_gets_no_network(
    folder: Path, network: dict | None
) -> None:
    sandbox = {"enabled": True} | ({} if network is None else {"network": network})
    (folder / "settings.json").write_text(json.dumps({"sandbox": sandbox}))
    carried = read_owner_settings().sandbox["network"]
    assert carried["strictAllowlist"] is True
    assert carried["allowedDomains"] == [] and not carried.get("allow")


def test_a_config_folder_that_would_be_a_wildcard_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "me[1]"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    (folder / "settings.json").write_text('{"permissions": {"deny": ["Read(/x)"]}}')
    with pytest.raises(ValueError, match="wildcards"):
        read_owner_settings()


def test_restricting_settings_are_carried_and_the_rest_logged(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    limits = {"blockReadsOutsideWorkingDirectories": True, "denyInsteadOfPrompting": True}
    carried = {
        "availableModels": ["sonnet"],
        "disableSomethingNew": True,
        "enableArtifact": False,
        "crossSessionInbound": "refuse",
    }
    left = {
        "enableWorkflows": True,  # Grants something.
        "remoteControlAtStartup": True,
        "disableAllHooks": True,  # Would switch off the room's own guard.
        "restrictSomethingNew": "x",
    }
    permissions = {**limits, "allow": ["Bash"], "defaultMode": "acceptEdits"}
    (folder / "settings.json").write_text(
        json.dumps({**carried, **left, "permissions": permissions})
    )

    flags = json.loads(flag_settings((), is_room=True))

    assert flags["disableAllHooks"] is False
    known = {"disableAllHooks", "permissions", "attribution"}
    assert {name: flags[name] for name in flags.keys() - known} == carried
    assert limits.items() <= flags["permissions"].items()
    assert not {"allow", "defaultMode"} & flags["permissions"].keys()
    assert all(name in caplog.text for name in (*left, "permissions.allow"))
