"""`setup update` on real git repos, with the units, uv and npm faked: what it stops, that it
always starts it again, and that the owner's own commits and edits survive."""

import signal

import pytest

from signal_setup import moved_away
from signal_setup.autostart.scheduler import TaskState
from signal_setup.update import command, lock, plan, record, services

from .conftest import DESK, JOB, RELOAD, SESSIONS, START, STOP, World, commit, git, snapshot


def test_updates_under_local_commits_and_edits_with_signal_stopped(world: World) -> None:
    commit(world.root, "life/log.md", "a local commit\n")
    (world.root / "life/log.md").write_text("an edit\n")
    commit(world.upstream, "tools/mail/uv.lock", "new")
    assert world.update() == 0
    assert world.did == [STOP, "sync mail", RELOAD, START]
    assert (world.root / "life/log.md").read_text() == "an edit\n"
    assert (world.root / "tools/mail/uv.lock").read_text() == "new"
    shown = "\n".join(world.said)
    assert "1 agent is working and will stop: s-1" in shown
    assert "trading desk restarts" in shown
    assert "cut off: signal-jobhunt" in shown


@pytest.mark.parametrize("why", ["nothing new", "no", "check", "inside"])
def test_leaves_signal_running(world: World, why: str) -> None:
    if why != "nothing new":
        commit(world.upstream, "new.md", "x")
    world.answer, world.is_inside = "" if why == "no" else "y", why == "inside"
    assert world.update(is_check=why == "check") == (1 if why == "inside" else 0)
    assert world.did == []
    assert not (world.root / "new.md").exists()


def test_a_failed_sync_still_starts_signal(world: World) -> None:
    commit(world.upstream, "tools/mail/uv.lock", "new")
    world.fails = "sync"
    assert world.update(is_yes=True) == 1
    assert world.did == [STOP, "sync mail", RELOAD, START]


def test_work_made_while_signal_stops_is_kept(world: World) -> None:
    """The life sync can commit, and the owner can save a file, after the version was prepared."""
    commit(world.upstream, "life/notes.md", "theirs\n")
    normal = world.run

    def run(argv, cwd, is_shown):
        if " ".join(argv) == STOP:
            commit(world.root, "life/log.md", "late commit\n")
        return normal(argv, cwd, is_shown)

    world.run = run
    world.before_switch = lambda: (world.root / "life/notes.md").write_text("late edit\n")
    assert world.update(is_yes=True) == 1
    assert world.did == [STOP, RELOAD, START]
    assert (world.root / "life/notes.md").read_text() == "late edit\n"
    git(world.root, "checkout", "--", "life/notes.md")
    world.before_switch, world.run = None, normal
    assert world.update(is_yes=True) == 0
    assert (world.root / "life/log.md").read_text() == "late commit\n"
    assert (world.root / "life/notes.md").read_text() == "theirs\n"


STOP_SIGNALS = [
    getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)
]


@pytest.mark.parametrize("number", STOP_SIGNALS)
@pytest.mark.parametrize("when", ["preparing", "switching"])
def test_a_stop_signal_keeps_every_edit(world: World, number: int, when: str) -> None:
    commit(world.root, "life/log.md", "a local commit\n")
    (world.root / "life/log.md").write_text("an edit\n")
    (world.root / "life/staged.md").write_text("staged\n")
    git(world.root, "add", "life/staged.md")
    (world.root / "life/loose.md").write_text("loose\n")
    commit(world.upstream, "life/notes.md", "theirs\n")
    before, handler = snapshot(world.root), signal.getsignal(number)
    normal = world.run

    def run(argv, cwd, is_shown):
        if when == "preparing" and argv[:2] == ("git", "rebase"):
            signal.raise_signal(number)
        return normal(argv, cwd, is_shown)

    world.run = run
    if when == "switching":
        world.before_switch = lambda: signal.raise_signal(number)
    assert world.update(is_yes=True) == 1
    assert world.did == ([] if when == "preparing" else [STOP, RELOAD, START])
    assert signal.getsignal(number) == handler
    after = snapshot(world.root)
    assert after[1:4] == before[1:4] and after[5:] == before[5:]
    assert (after == before) == (when == "preparing")
    world.run, world.before_switch = normal, None
    assert world.update(is_yes=True) == 0
    assert (world.root / "life/notes.md").read_text() == "theirs\n"
    assert (world.root / "life/log.md").read_text() == "an edit\n"


def test_a_terminal_that_has_gone_does_not_stop_the_start(world: World) -> None:
    commit(world.upstream, "new.md", "x")

    def closed(_text: str) -> None:
        raise OSError(5, "Input/output error")

    deps = command.Deps(world.run, world, lambda _: "y", closed, world.sync)
    deps.is_inside, deps.settle_s, deps.steady_s, deps.stop_wait_s = (lambda: False), 0, 0, 0
    assert command.run_update(world.root, False, True, deps) == 0
    assert world.did[-2:] == [RELOAD, START]


def test_a_failed_reload_still_starts_signal_and_says_so(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    world.fails = "daemon-reload"
    assert world.update(is_yes=True) == 1
    assert world.did[-2:] == [RELOAD, START]
    assert any("WARNING" in line and "daemon-reload" in line for line in world.said)


def test_units_still_shutting_down_leave_the_files_alone(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    world.stays_up = True
    assert world.update(is_yes=True) == 1
    assert not (world.root / "new.md").exists()
    assert world.did[-2:] == [RELOAD, START]
    assert f"didn't stop in time: {SESSIONS}\nNothing was changed" in "\n".join(world.said)


def test_one_still_shutting_down_is_waited_for_when_nothing_else_runs(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    world.up = {SESSIONS: "deactivating"}
    assert world.update(is_yes=True) == 1
    assert not (world.root / "new.md").exists() and "didn't stop in time" in world.said[-1]


def test_a_service_the_owner_stopped_stays_off(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    del world.up[DESK]
    assert world.update(is_yes=True) == 0
    assert DESK not in world.up and SESSIONS in world.up
    assert "--job-mode=ignore-dependencies" in world.did[-1]  # or the target would start it


@pytest.mark.parametrize("is_new", [False, True])
def test_the_run_after_a_killed_one_starts_signal_first(world: World, is_new: bool) -> None:
    record.write_json(world.root / services.STOPPED_FILE, [SESSIONS, DESK])
    world.up = {SESSIONS: "deactivating"}
    if is_new:
        commit(world.upstream, "new.md", "x")
    world.fails = "ignore-dependencies"  # a start that fails is tried again by the next run
    assert world.update(is_check=True) == (0 if is_new else 1)
    assert is_new or "isn't all running" in world.said[-1]
    world.fails = ""
    assert world.update(is_check=True) == 0
    assert world.up == {SESSIONS: "active", DESK: "active"}
    assert not (world.root / services.STOPPED_FILE).exists()


def test_the_run_after_a_killed_one_skips_a_unit_that_is_gone(world: World) -> None:
    record.write_json(world.root / services.STOPPED_FILE, [SESSIONS, DESK])
    world.up, world.show[DESK] = {}, "not-found\n"
    assert world.update(is_check=True) == 0
    assert world.up == {SESSIONS: "active"}


def test_a_check_starts_nothing_once_signal_has_moved(world: World) -> None:
    record.write_json(world.root / services.STOPPED_FILE, [SESSIONS])
    record.write_json(world.root / moved_away.AWAY_FILE, {"state": "moved", "other": "newpc"})
    assert world.update(is_check=True) == 0
    assert world.did == []


@pytest.mark.parametrize("fails", ["", "sync"])
def test_ctrl_c_after_the_start_says_what_happened(world: World, fails: str) -> None:
    commit(world.upstream, "tools/mail/uv.lock", "new")
    normal, world.fails = world.run, fails

    def run(argv, cwd, is_shown):
        if argv[2:3] == ("show",):
            raise KeyboardInterrupt
        return normal(argv, cwd, is_shown)

    world.run = run
    assert world.update(is_yes=True) == command.EXIT_INTERRUPTED
    said = "\n".join(world.said)
    assert "Nothing was changed" not in said and "checking that Signal is back" in said
    assert ("isn't finished" if fails else "update itself is done") in said


def test_a_second_run_finishes_what_a_failed_one_left(world: World) -> None:
    commit(world.upstream, "tools/mail/uv.lock", "new")
    world.fails = "sync"
    assert world.update(is_yes=True) == 1
    world.fails, world.did = "", []
    assert world.update(is_yes=True) == 0
    assert "sync mail" in world.did
    assert record.read_synced(world.root) == git(world.root, "rev-parse", "HEAD").strip()
    world.did = []
    assert world.update(is_yes=True) == 0 and world.did == []


def test_an_unknown_record_does_everything(world: World) -> None:
    (world.root / ".setup").mkdir()
    (world.root / ".setup/update.json").write_text("{half")
    assert world.update(is_yes=True) == 0
    assert "sync mail" in world.did


@pytest.mark.parametrize(
    ("shown", "says"),
    [
        ("SubState=auto-restart\nNRestarts=0", "waiting to restart"),
        ("SubState=running\nNRestarts=2", "restarted 2 time"),
    ],
)
def test_a_crash_looping_unit_is_not_called_up(world: World, shown: str, says: str) -> None:
    commit(world.upstream, "new.md", "x")
    world.show[SESSIONS] = shown
    assert world.update(is_yes=True) == 1
    out = chr(10).join(world.said)
    assert says in out and SESSIONS in out and "up to date" not in out


def test_a_second_update_at_once_is_refused(world: World) -> None:
    commit(world.upstream, "new.md", "x")
    (world.root / ".git/signal-main-checkout.lock").write_text("1 1")
    assert world.update(is_yes=True) == 1
    assert world.did == []
    (world.root / ".git/signal-main-checkout.lock").unlink()
    assert world.update(is_yes=True) == 0
    assert not (world.root / ".git/signal-main-checkout.lock").exists()
    with lock.checkout_lock(world.root):  # taken over, because it held it for too long
        (world.root / ".git/signal-main-checkout.lock").write_text("1 1")
    assert (world.root / ".git/signal-main-checkout.lock").exists()


def test_says_the_branch_the_desk_and_the_application(world: World) -> None:
    git(world.root, "checkout", "-qb", "dev")
    git(world.root, "push", "-q", "-u", "origin", "dev")
    git(world.upstream, "checkout", "-q", "dev")
    commit(world.upstream, "new.md", "x")
    world.units[JOB] = TaskState(True, True)
    world.tools["jobhunt"] = (0, '{"going": true}')
    assert world.update(is_check=True) == 0
    shown = "\n".join(world.said)
    assert "branch dev, not main. It follows origin/dev" in shown
    assert "it has 3 open trades" in shown
    assert "job application is in progress" in shown
    world.said.clear()
    world.tools = {"trading-desk": (1, "oops"), "jobhunt": (127, "")}
    world.update(is_check=True)
    shown = "\n".join(world.said)
    assert "couldn't tell whether it has open trades" in shown
    assert "couldn't tell whether a job application" in shown


def test_refuses_on_windows_and_with_an_edition_file(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    (world.root / command.EDITION_FILE).write_text("")
    assert world.update(is_yes=True) == 1
    (world.root / command.EDITION_FILE).unlink()
    monkeypatch.setattr(command.platforms, "current", lambda: "windows")
    assert world.update(is_yes=True) == 1
    assert world.did == []


def test_what_a_change_needs() -> None:
    needed = plan.needs(["packages/confirm/uv.lock", "tools/console/web/src/a.ts", "life/x.md"])
    assert needed == plan.Needs(frozenset({"confirm"}), web_packages=False, web_build=True)
