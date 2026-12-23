"""`setup update`: pull, sync, build and restart Signal, after saying what that interrupts.

The steps and why they're in this order are in this package's README.
"""

from pathlib import Path

from signal_setup import platforms
from signal_setup.sync import marker, targets
from signal_setup.update import plan, record, services
from signal_setup.update.deps import (
    Deps,
    UpdateError,
    git,
    run_command,
    run_step,
    runs_inside_signal,
    say_quietly,
)
from signal_setup.update.health import report
from signal_setup.update.lock import checkout_lock
from signal_setup.update.pull import CutOff, Prepared, prepare, switch
from signal_setup.update.signals import ignore_all, signals_as_errors

__all__ = ["Deps", "UpdateError", "run_command", "run_update", "runs_inside_signal"]

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130
SESSIONS_UNIT = "signal-sessions.service"
EDITION_FILE = ".signal-edition"
MAIN_BRANCH = "main"
NOTHING = "Nothing was changed."
# `uv run` in a tool's folder without syncing it, the way Signal's own calls do.
_UV_RUN = ("uv", "run", "--frozen", "--no-sync", "--project")


def run_update(root: Path, is_check: bool, is_yes: bool, deps: Deps | None = None) -> int:
    """Bring the checkout up to date and restart what runs from it.

    Args:
        root: The checkout.
        is_check: Only say what's new and what would restart.
        is_yes: Don't ask before stopping Signal.
        deps: The outside world (tests pass fakes).

    Returns:
        0 when it's up to date (or the owner said no), 1 when a step failed, 130 on Ctrl+C
        before it began or while it checked that Signal is back.
    """
    deps = deps or Deps()
    deps.say = say_quietly(deps.say)
    try:
        _refuse_elsewhere(root)
        return _update(root, is_check, is_yes, deps)
    except (UpdateError, RuntimeError, OSError) as error:
        deps.say(f"setup update: {error}")
        return EXIT_FAILED
    except KeyboardInterrupt:
        deps.say(f"setup update: stopped. {NOTHING}")
        return EXIT_INTERRUPTED


def _refuse_elsewhere(root: Path) -> None:
    if platforms.current() != platforms.LINUX:
        raise UpdateError("this works on Linux only for now")
    if (root / EDITION_FILE).is_file():
        raise UpdateError("this edition updates with `console update apply`")


def _update(root: Path, is_check: bool, is_yes: bool, deps: Deps) -> int:
    not_started = services.start_first(root, deps)
    git(root, deps, "fetch", "--quiet")
    _say_branch(root, deps)
    new = git(root, deps, "log", "--oneline", "--no-decorate", "HEAD..@{upstream}").splitlines()
    behind = [name for name, folder in targets.targets(root).items() if marker.is_behind(folder)]
    synced = record.read_synced(root)
    unfinished = not _needs(root, deps, _base(root, deps, synced, None)).is_empty()
    if not new and not behind and not unfinished:
        if not_started:
            raise UpdateError(
                "Signal has the newest version, but it isn't all running (see above)."
            )
        deps.say("Signal is up to date.")
        return 0
    states = deps.scheduler.states()
    running = [name for name, state in states.items() if state.running]
    deps.say(f"{len(new)} new commit{'' if len(new) == 1 else 's'}.")
    if unfinished:
        deps.say(
            "Finishing what was pulled earlier (a stopped update, a landing or a pull by hand)."
        )
    busy = _busy_agents(root, deps) if SESSIONS_UNIT in running else []
    desk = _open_trades(root, deps) if plan.TRADING_DESK in running else None
    going = _application_going(root, deps) if plan.JOB_HUNT in running else None
    deps.say("\n".join(plan.warnings(states, busy, desk, going)))
    if is_check:
        return 0
    if deps.is_inside():
        raise UpdateError("run this in a terminal of your own: it stops the service it's in now")
    if not is_yes and deps.ask("Update now? [y/N] ").strip().lower() not in ("y", "yes"):
        deps.say(NOTHING)
        return 0
    return _apply(root, deps, behind, synced)


def _apply(root: Path, deps: Deps, behind: list[str], synced: str | None) -> int:
    """Everything after the question. Every way it ends says what is true of the files then."""
    upstream = git(root, deps, "rev-parse", "@{upstream}").strip()
    restart = services.Restart()
    failure = ended = None
    try:
        with signals_as_errors():
            try:
                with checkout_lock(root):
                    # A clash ends the update here, with Signal still running.
                    prepared = prepare(root, deps)
                    if synced is None:
                        # From here no usable commit means "an update began, maybe unfinished".
                        record.write_synced(root, record.UNKNOWN)
                    with services.stopped(root, deps, restart):
                        _bring_up_to_date(root, prepared, behind, synced, deps)
            except (RuntimeError, OSError) as error:
                ignore_all()  # said after checking that Signal is back
                failure = UpdateError(f"{error}\n{_files_now(root, deps, upstream, error)}")
            ended = f"setup update: {failure}" if failure else "The update itself is done."
        return report(root, restart, failure, deps)
    except KeyboardInterrupt:
        if ended is None:
            raise  # before anything began
        deps.say(ended)
        if restart.units:
            deps.say("Stopped before checking that Signal is back. `setup autostart` shows it.")
        return EXIT_INTERRUPTED


def _files_now(root: Path, deps: Deps, upstream: str, error: Exception) -> str:
    """What a failed update did to the checkout, in words."""
    if isinstance(error, CutOff):
        return "Some files may already be the new version's. Run this again to finish."
    code, _ = deps.run(("git", "merge-base", "--is-ancestor", upstream, "HEAD"), root, False)
    if code == 1:  # not in there
        return NOTHING
    return "The new version's files are in, but the update isn't finished. Run this again."


def _say_branch(root: Path, deps: Deps) -> None:
    """Name the branch when it isn't main, since that's the one this follows."""
    names = git(root, deps, "rev-parse", "--abbrev-ref", "HEAD", "@{upstream}").split()
    if names[0] != MAIN_BRANCH:
        deps.say(
            f"This checkout is on branch {names[0]}, not {MAIN_BRANCH}. It follows {names[-1]}."
        )


def _base(root: Path, deps: Deps, synced: str | None, before: str | None) -> str | None:
    """The commit to count changes from: the last one fully done; None when that's unknown.

    With no record at all, the commit before the pull (or HEAD, before one).
    """
    if synced is None:
        return before or git(root, deps, "rev-parse", "HEAD").strip()
    return synced or None


def _needs(root: Path, deps: Deps, base: str | None) -> plan.Needs:
    """What changed from `base` to now needs; everything when `base` is unknown or gone."""
    everything = plan.everything(targets.targets(root))
    if base is None:
        return everything
    code, out = deps.run(("git", "diff", "--name-only", base, "HEAD"), root, False)
    return plan.needs(out.splitlines()) if code == 0 else everything


def _run_tool(
    root: Path, deps: Deps, project: str, args: tuple[str, ...], ok: tuple[int, ...] = (0,)
) -> str | None:
    """What a tool's own command printed, or None when it ended with a code outside `ok`."""
    code, out = deps.run((*_UV_RUN, f"tools/{project}", project, *args), root, False)
    return out if code in ok else None


def _busy_agents(root: Path, deps: Deps) -> list[str] | None:
    out = _run_tool(root, deps, "sessions", ("list",))
    return None if out is None else plan.busy_agents(out)


def _open_trades(root: Path, deps: Deps) -> int | None:
    out = _run_tool(root, deps, "trading-desk", ("stats", "--json"))
    return None if out is None else plan.open_trades(out)


def _application_going(root: Path, deps: Deps) -> bool | None:
    out = _run_tool(root, deps, "jobhunt", ("status",), ok=(0, 1))
    return None if out is None else plan.application_going(out)


def _bring_up_to_date(
    root: Path, prepared: Prepared, behind: list[str], synced: str | None, deps: Deps
) -> None:
    """Switch to the new version, then sync and build what changed since the last full update."""
    pulled = switch(root, deps, prepared)
    needed = _needs(root, deps, _base(root, deps, synced, prepared.before))
    projects = targets.targets(root)
    failed = []
    for name in sorted(needed.sync | set(behind)):
        is_set_up = name in projects and (projects[name] / ".venv").is_dir()
        if is_set_up and name != targets.SETUP_NAME and deps.sync(root, name) != 0:
            failed.append(name)
    web = root / plan.WEB_PREFIX
    if needed.web_build and (web / "node_modules").is_dir():
        deps.say("Building the console's page...")
        if needed.web_packages:
            run_step(web, deps, "npm", "ci")
        run_step(web, deps, "npm", "run", "build")
    if targets.SETUP_NAME in needed.sync:
        # Last: these are the files this very program runs from.
        run_step(root, deps, "uv", "sync", "--project", "tools/setup", "--frozen")
    if failed:
        raise UpdateError(f"these couldn't be synced: {', '.join(failed)}")
    record.write_synced(root, pulled)
