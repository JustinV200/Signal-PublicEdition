"""Every M3 command still parses, with commands found by discovery."""

import pytest

from signal_rooms.cli import build_parser, main

HELLO_ID = "ab" * 32


@pytest.mark.parametrize(
    "argv",
    [
        ["identity", "init", "--name", "A"],
        ["profile", "show"],
        ["relays", "show"],
        ["daemon"],
        ["status"],
        ["hello", HELLO_ID],
        ["peers"],
        ["check"],
    ],
)
def test_m3_commands_parse(argv):
    assert callable(build_parser().parse_args(argv).handler)


@pytest.mark.parametrize("role", ["room_agent", "room_request"])
def test_room_roles_cannot_run_the_command(role, monkeypatch, capsys):
    monkeypatch.setenv("SIGNAL_AGENT_ROLE", role)
    for argv in (["share", "send", "--room", HELLO_ID, "x"], ["mcp"], ["events"]):
        assert main(argv) == 1
        assert "Room agents can't use the rooms command." in capsys.readouterr().err


@pytest.mark.parametrize("role", ["manager", None])
def test_other_roles_still_can(role, monkeypatch, capsys):
    monkeypatch.delenv("SIGNAL_AGENT_ROLE", raising=False)
    if role:
        monkeypatch.setenv("SIGNAL_AGENT_ROLE", role)
    with pytest.raises(SystemExit) as done:  # argparse's own exit: past the role check
        main(["--help"])
    assert done.value.code == 0
