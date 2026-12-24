"""The owner's list: what matches an entry, what never does, and that doubt allows nothing."""

import json
import sys
from pathlib import Path

import pytest

from claude_sessions.cli.main import main
from claude_sessions.config import read_only_file
from claude_sessions.read_only import ListedCommands, ReadOnlyListError

PLAIN, WITH_WORD = "/opt/x/tool look things --json", "/opt/x/tool look thing *"


@pytest.fixture
def listed(tmp_path: Path) -> ListedCommands:
    path = tmp_path / "list.json"
    path.write_text(json.dumps({"commands": [PLAIN, WITH_WORD]}))
    return ListedCommands(path)


def _allows(listed: ListedCommands, command: object, tool: str = "Bash", **more: object) -> bool:
    return listed.allows(tool, {"command": command, **more}, Path("/work/repo"))


@pytest.mark.parametrize(
    "command",
    [
        PLAIN,
        "/opt/x/tool look thing 192.168.1.4",
        "/opt/x/tool look thing aa:bb:cc:dd:ee:ff",
        f"/bin/bash -lc '{PLAIN}'",  # As Codex reports it.
    ],
)
def test_listed_commands_run(listed: ListedCommands, command: str) -> None:
    assert _allows(listed, command, description="Look", timeout=1000)
    assert _allows(listed, command, "PowerShell")


@pytest.mark.parametrize(
    "command",
    [
        "tool look things --json",
        "./tool look things --json",
        "/opt/x/../x/tool look things --json",
        "/opt/x/tool look things",
        *(
            PLAIN + rest
            for rest in (
                "\n",
                " ",
                " --all",
                "; id",
                " | sh",
                " > f",
                " & id",
                "\nid",
                "\rid",
                "$(id)",
            )
        ),
        *(
            f"/opt/x/tool look thing {word}"
            for word in (
                *("", "*", "a b", "-x", "--all", "../x", "/etc", "$(id)", "`id`", "$HOME", "~"),
                *("a;id", "a|id", "a&", "a>f", "a\n", "a\nid", "'a'", '"a"', "a\\", "{a,b}", "а"),
            )
        ),
        f"PATH=/tmp {PLAIN}",
        f"/bin/bash -lc '{PLAIN}; id'",
        f"/bin/bash -lc '{PLAIN}' x",
        f"/bin/bash -lc '{PLAIN}'; id",
        f"/tmp/bash -lc '{PLAIN}'",
        None,
        "",
    ],
)
def test_nothing_rides_along(listed: ListedCommands, command: object) -> None:
    assert not _allows(listed, command)
    assert not _allows(listed, command, "PowerShell")


def test_other_tools_input_and_places_ask(listed: ListedCommands, tmp_path: Path) -> None:
    call = {"command": PLAIN}
    assert not listed.allows("Write", call, Path("/work"))
    assert not _allows(listed, PLAIN, run_in_background=True)
    assert not _allows(listed, PLAIN, dangerouslyDisableSandbox=True)
    assert not listed.allows("Bash", call, Path("/opt/x"))  # The agent could rewrite it.
    # A private job's word could carry its text to whatever the program contacts.
    assert listed.allows("Bash", call, Path("/work"), is_private=True)
    word = {"command": "/opt/x/tool look thing a"}
    assert not listed.allows("Bash", word, Path("/work"), is_private=True)


@pytest.mark.parametrize(
    "text",
    ["", "[]", "{", "[" * 100_000, '{"commands": "x"}', '{"commands": [1]}'],
    # Short: Windows puts the test's id in the environment.
    ids=["empty", "list", "cut", "deep", "text", "number"],
)
def test_a_broken_list_allows_nothing_and_is_kept(tmp_path: Path, text: str) -> None:
    path = tmp_path / "list.json"
    path.write_text(text)
    listed = ListedCommands(path)
    assert not _allows(listed, PLAIN)
    with pytest.raises(ReadOnlyListError):
        listed.remove(PLAIN)
    assert path.read_text() == text


@pytest.mark.parametrize(
    "command",
    [
        "/usr/bin/python3.13 -m x",
        "/usr/bin/timeout 5 *",
        "/bin/sh x",
        "C:/x/pwsh.exe x",
        "C:/x/npx.ps1 x",
        "/usr/bin/curl x",
        "uptime",
        "/a/../b",
        "/a x;y",
        "/a  b",
    ],
)
def test_unfit_entries_are_refused_and_ignored(tmp_path: Path, command: str) -> None:
    path = tmp_path / "list.json"
    with pytest.raises(ReadOnlyListError):
        ListedCommands(path).add(command)
    path.write_text(json.dumps({"commands": [command]}))
    assert ListedCommands(path).commands() == ()
    assert not _allows(ListedCommands(path), command)


@pytest.mark.skipif(sys.platform == "win32", reason="links need rights there")
def test_a_link_loop_stops_only_its_own_entry(tmp_path: Path) -> None:
    loop = tmp_path / "loop"
    loop.symlink_to(loop)
    path = tmp_path / "list.json"
    path.write_text(json.dumps({"commands": [f"{loop} x", PLAIN]}))
    listed = ListedCommands(path)
    assert listed.commands() == (PLAIN,)
    assert _allows(listed, PLAIN) and not _allows(listed, f"{loop} x")


def test_the_owner_changes_it_from_the_terminal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(tmp_path / "state"))
    program = tmp_path / "tool"
    program.write_text("")
    command = f"{program.as_posix()} look *"
    listed = ListedCommands(read_only_file(tmp_path / "state"))
    assert main(["read-only", "add", command]) == 0
    assert main(["read-only", "add", command, f"{program.as_posix()} list"]) == 0
    assert listed.commands() == (command, f"{program.as_posix()} list")
    monkeypatch.setenv("SIGNAL_AGENT_ID", "s-1")
    assert main(["read-only", "remove", command]) == 2
    monkeypatch.delenv("SIGNAL_AGENT_ID")
    assert main(["read-only", "remove", *listed.commands()]) == 0
    assert listed.commands() == ()
