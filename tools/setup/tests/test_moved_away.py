"""While Signal is moving or has moved, `setup` turns nothing on; looking and `off` still work."""

import pytest

from signal_setup import moved_away
from signal_setup.cli import main as cli

# Every way to turn something on or run a step.
REFUSED = (
    [],
    ["--port", "8790"],
    ["ui"],
    ["--no-ui"],
    ["sessions"],
    ["step", "sessions", "install"],
    ["auto"],
    ["apply", "sessions", "install"],
    ["wire", "--yes"],
    ["config"],
    ["config", "sessions", "--set", "a=b"],
    ["active", "sessions", "on"],
    ["autostart", "scheduler", "on"],
    ["autostart", "scheduler", "set", "--when", "15min"],
    ["update"],
)
ALLOWED = (
    ["status"],
    ["list"],
    ["config", "sessions", "--list"],
    ["active", "sessions", "off"],
    ["autostart"],
    ["autostart", "scheduler", "off"],
    ["autostart", "scheduler", "check"],
    ["autostart", "scheduler", "remove"],
    ["update", "--check"],
)


UNCLEAR = "because of a move to or from another PC."


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (None, None),
        ('{"v":1,"state":"moving","other":"newpc"}', "while it moves to newpc."),
        ('{"v":1,"state":"moved","other":"newpc"}', ": it has moved to newpc."),
        ('{"v":1,"state":"arriving","other":"oldpc"}', "until the move from oldpc is finished."),
        ("{half a fi", UNCLEAR),
        ('{"v":1,"state":"moving","other":""}', UNCLEAR),
    ],
)
def test_nothing_is_turned_on_while_away(tmp_path, monkeypatch, capsys, content, says):
    if content is not None:
        away = tmp_path / moved_away.AWAY_FILE
        away.parent.mkdir(parents=True)
        away.write_text(content, encoding="utf-8")
    ran = []
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(cli, "_dispatch", lambda _root, args: ran.append(args) or 0)
    monkeypatch.setattr(cli, "run_setup", lambda *args: ran.append(args))
    monkeypatch.setattr(cli.ui_launch, "launch", lambda *args, **kwargs: ran.append(args) or 0)

    for argv in REFUSED:
        before = len(ran)
        code = cli.main(argv)
        said = capsys.readouterr().err
        if says is None:
            assert (code, len(ran)) == (0, before + 1), argv
        else:
            assert (code, len(ran)) == (1, before), argv
            assert says in said and "See `fleet status`." in said
    for argv in ALLOWED:
        before = len(ran)
        assert (cli.main(argv), len(ran)) == (0, before + 1), argv
