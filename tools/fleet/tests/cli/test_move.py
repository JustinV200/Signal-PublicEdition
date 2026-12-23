"""The commands, end to end over two made-up PCs."""

import json
import subprocess

import pytest
from support.fleet_pcs import ENV_SECRET, SECRETS, TOKEN, WINDOWS, Pair, task

from signal_fleet import checklist
from signal_fleet.cli import new_side, old_side, undo
from signal_fleet.cli.main import build_parser, run_command
from signal_fleet.errors import FleetError
from signal_fleet.paths import FleetPaths


def move(pair: Pair) -> None:
    thread = pair.start_new(new_side.migrate_new)
    old_side.migrate_old(pair.old.ctx)
    thread.join(60)
    assert not thread.is_alive(), pair.new.text
    assert pair.new_failure is None, f"{pair.new_failure!r}\n{pair.new.text}"


def fleet(side, *argv: str) -> int:
    return run_command(side.ctx, build_parser().parse_args(argv))


def everywhere(pair: Pair) -> str:
    """All that was said, asked, put on a command line, logged or kept as fleet's state."""
    text = []
    for side in (pair.old, pair.new):
        text += side.said + side.asked + [" ".join(argv) for argv in side.programs.argvs]
        for path in side.ctx.paths.state.rglob("*"):
            # from-old-pc/ and replaced/ hold the owner's own files, not fleet's records.
            # arrived/ is the staged copy, .env included, until the move ends (an accepted limit).
            kept = {"from-old-pc", "replaced", "arrived"} & set(path.parts)
            if path.is_file() and not kept:
                text.append(path.read_bytes().decode("utf-8", "replace"))
    return "\n".join(text)


def test_a_whole_move_and_no_secret_anywhere(pair):
    pair.old.ctx.env = {"CLAUDE_CODE_OAUTH_TOKEN": TOKEN}
    move(pair)
    old, new = pair.old.pc.root, pair.new.pc.root
    assert ENV_SECRET in (new / ".env").read_text()
    assert (new / "tools/rooms/.state/identity.json").is_file()
    assert not (old / "tools/rooms/.state/identity.json").exists()
    # The job runner's contract: the old PC lets go, byte for byte; the new one has no claim.
    assert (old / "tools/jobhunt/.state/runner.json").read_bytes() == b'{"v":1,"machine":null}'
    assert not (new / "tools/jobhunt/.state/runner.json").exists()
    assert pair.new.ctx.paths.old_applications.is_file()
    assert not pair.new.ctx.paths.away.exists()
    assert json.loads(pair.old.ctx.paths.away.read_text())["state"] == "moved"
    assert not (pair.new.ctx.paths.state / "arrived").exists()
    assert "Done: this PC has taken over from alpha" in pair.new.text
    assert "Done on this PC: beta is your Signal now" in pair.old.text
    found = everywhere(pair)
    for secret in SECRETS:
        assert secret not in found, secret


@pytest.mark.parametrize("step", ["rooms identity send", "rooms identity receive"])
def test_a_failing_secret_step_stops_in_words_without_the_secret(pair, step):
    side = pair.old if "send" in step else pair.new
    side.programs.fails.add(step)
    thread = pair.start_new(new_side.migrate_new)
    with pytest.raises(FleetError) as stopped:
        old_side.migrate_old(pair.old.ctx)
    assert "it said no" in str(stopped.value) and "fleet cancel" in str(stopped.value)
    assert (pair.old.pc.root / "tools/rooms/.state/identity.json").is_file()
    found = everywhere(pair) + str(stopped.value)
    assert not [secret for secret in SECRETS if secret in found]
    # And the way back: the new PC is still listening, so cancel works from the old one.
    pair.old.answers["The code on"] = pair.typed_code
    pair.old.ctx.ask = pair.old.ask
    undo.cancel(pair.old.ctx)
    thread.join(30)
    assert "cancelled the move" in pair.new.text
    assert not pair.old.ctx.paths.away.exists() and not pair.new.ctx.paths.away.exists()


@pytest.mark.skipif(not WINDOWS, reason="only Windows opens the job passwords")
def test_a_vault_that_wont_take_the_logins_can_be_skipped(pair):
    pair.new.programs.fails.add("vault import")
    pair.new.answers["skip"] = "skip"
    move(pair)
    ids = {item.id for item in checklist.load(pair.new.ctx.paths)}
    assert {"site:jobs.example.com", "site:half.example.com"} <= ids


def test_no_then_cancel_puts_both_pcs_back(pair):
    pair.old.answers["Hand over now"] = "no"
    thread = pair.start_new(new_side.migrate_new)
    old_side.migrate_old(pair.old.ctx)
    assert "Nothing was handed over" in pair.old.text
    undo.cancel(pair.old.ctx)
    thread.join(30)
    for side in (pair.old, pair.new):
        assert not side.ctx.paths.away.exists()
        assert side.programs.on() == set(side.programs.tasks)
    assert "as it was before the move to beta" in pair.old.text
    assert not (pair.new.ctx.paths.state / "arrived").exists()
    assert fleet_refs(pair.new.pc.root) == ""  # what was fetched to check is gone too


def fleet_refs(repo) -> str:
    argv = ["git", "-C", str(repo), "for-each-ref", "refs/fleet"]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(argv, capture_output=True, text=True, check=True, creationflags=flags)
    return done.stdout


def test_trading_desk_waits_for_its_line(pair):
    # This PC has its own config, so the old one's is kept aside and the tool held.
    own = pair.new.pc.root / "tools/trading-desk/config.toml"
    own.parent.mkdir(parents=True, exist_ok=True)
    own.write_text('data = "elsewhere"\n')
    pair.new.programs.tasks[task("trading-desk")].enabled = False
    move(pair)
    assert "off until you tick its line in `fleet checklist`: trading-desk" in pair.new.text
    assert task("trading-desk") not in pair.new.programs.on()
    assert task("rooms") in pair.new.programs.on()

    answers = iter(["later", "quit"])
    pair.new.answers["done / later / quit"] = lambda: next(answers)
    pair.new.said.clear()
    assert fleet(pair.new, "checklist") == 0
    assert "Not yet: running setup again" in pair.new.text
    assert task("trading-desk") not in pair.new.programs.on()

    # A restart later, the line is still there; ticking it turns on what was on.
    assert checklist.open_items(pair.new.ctx.paths)[0].holds == "trading-desk"
    answers = iter(["done", "quit"])
    assert fleet(pair.new, "checklist") == 0
    assert task("trading-desk") in pair.new.programs.on()


def test_two_config_lines_only_the_last_one_turns_the_tool_on(tmp_path):
    here = FleetPaths(tmp_path / "Signal", tmp_path / "home")
    lines = [checklist.Item(f"config:{n}", "w", None, False, "rcs") for n in (1, 2)]
    checklist.save(here, lines)
    turned: list[str] = []
    for answers in (["done", "quit"], ["done"]):
        replies = iter(answers)
        checklist.walk(here, lambda q, replies=replies: next(replies), lambda *a: None,
                       lambda tool: turned.append(tool) or [])  # fmt: skip
        assert turned == ([] if answers[-1] == "quit" else ["rcs"])


def test_the_checklist_names_what_wasnt_carried(pair):
    pair.old.ctx.env = {"CLAUDE_CODE_OAUTH_TOKEN": TOKEN}
    pair.old.programs.vault = ["x"]
    move(pair)
    items = {item.id: item for item in checklist.load(pair.new.ctx.paths)}
    assert f"unknown:{task('Extra')}" in items
    assert "hidden" not in items[f"unknown:{task('Extra')}"].words  # never its arguments
    assert "CLAUDE_CODE_OAUTH_TOKEN" in items["token"].words
    assert "vault:github" in items
    assert "site:half.example.com" in items
    assert any(key.startswith("not-going:Unrelated") for key in items)
    assert items["jobs:take"].command == "uv run --project tools/jobhunt jobhunt runner take"
    assert "Claude Remote Control" in items["remote-control"].words
    assert not any(key.startswith("reenter:rooms") for key in items)
    rel = "tools/trading-desk/config.toml"
    if WINDOWS:  # the same OS both times: the config goes live
        assert f"config:{rel}" not in items
        assert (pair.new.pc.root / rel).is_file()
