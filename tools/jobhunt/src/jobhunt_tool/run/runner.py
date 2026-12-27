"""`jobhunt run` on Linux: one headless job-application run, as run.ps1 does it on Windows.

A real run happens only inside signal-jobhunt.service, which hides the vault and ends every
process on stop or timeout. Run by hand, it only asks systemd to start that service.
"""

import json
import os
import shutil
import signal
import sys
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from signal_brief import BriefPaths, NewEntry, append_entry
from signal_jsonstate import state_lock

from jobhunt_tool import paths
from jobhunt_tool.errors import Refused
from jobhunt_tool.one_pc import may_run
from jobhunt_tool.questions import default_files, sync_brief
from jobhunt_tool.run.claude import find_claude, run_claude
from jobhunt_tool.run.desktop import wait_for_desktop
from jobhunt_tool.run.lock import take_run_lock
from jobhunt_tool.run.log_lines import NOT_STARTED
from jobhunt_tool.run.notices import send_notices
from jobhunt_tool.run.past_list import past_list_words
from jobhunt_tool.run.run_log import RunLog, new_log
from jobhunt_tool.run.runbook import write_runbook_copy
from jobhunt_tool.run.unlisted import report_unlisted
from jobhunt_tool.run.vault_hidden import readable_vault, vault_folders
from jobhunt_tool.run_context import prepare
from jobhunt_tool.schedule import TaskError, run_program, service_is_running, start_task
from jobhunt_tool.settings import load_settings, require_run

SERVICE = "signal-jobhunt.service"
CGROUP_PATH = Path("/proc/self/cgroup")
NO_DESKTOP = "no desktop: nobody was logged in for 3 hours"
VAULT_READABLE = "the vault can be read from this run; run the schedule step of setup again"
EXIT_LOCKED = 2
EXIT_NO_CLAUDE = 3
EXIT_NO_SETTINGS = 5
EXIT_STOPPED = 143


def do_run(dry_run: bool) -> int:
    """Run, or ask systemd to. Returns the exit code (run.ps1's).

    Raises Refused when a hand run can't start the service.
    """
    if dry_run:
        return _locked_run(new_log(paths.LOGS_DIR), {}, dry_run=True)
    if not _in_service():
        return _ask_systemd()
    desktop = wait_for_desktop(run_program, time.sleep)
    log = new_log(paths.LOGS_DIR)
    if desktop is None:
        log.write(NOT_STARTED + NO_DESKTOP)
        return 0
    return _locked_run(log, desktop, dry_run=False)


def _in_service() -> bool:
    try:
        cgroup = CGROUP_PATH.read_text(encoding="utf-8")
    except OSError:
        return False
    return cgroup.strip().rsplit("/", 1)[-1] == SERVICE


def _ask_systemd() -> int:
    words = may_run(paths.REPO_ROOT, paths.STATE_DIR)
    if words:
        raise Refused(words)
    if service_is_running():
        raise Refused("a run is going")
    try:
        start_task()
    except TaskError as err:
        raise Refused(f"the run couldn't be started: {err}") from err
    print("started")
    return 0


def _locked_run(log: RunLog, desktop: dict[str, str], dry_run: bool) -> int:
    descriptor = take_run_lock(paths.LOGS_DIR / "run.lock")
    if descriptor is None:
        log.write("lock held by another run; exiting")
        return EXIT_LOCKED
    try:
        # Written at once: the checks can wait minutes on GitHub, and the console takes a run
        # with no log for one that didn't start.
        log.write("Checking past applications")
        # The checks come after the lock: the move tool writes away.json and then checks the
        # lock, so one side always sees the other.
        for words in _refusals(dry_run):
            log.write(NOT_STARTED + words)
            if not dry_run:
                return 0
        signal.signal(signal.SIGTERM, _stop)
        try:
            return _checked_run(log, desktop, dry_run)
        except SystemExit as err:
            log.end(err.code)
            raise
    finally:
        os.close(descriptor)


def _refusals(dry_run: bool) -> Iterator[str]:
    """Why this run may not start. Lazy, so a later check only runs if the earlier ones passed."""
    words = may_run(paths.REPO_ROOT, paths.STATE_DIR)
    if words:
        yield words
    # By hand nothing hides the vault: only the service does.
    if not dry_run and readable_vault(vault_folders(os.environ, Path.home())):
        yield VAULT_READABLE
    words = past_list_words(paths.REPO_ROOT)
    if words:
        yield words


def _stop(_signal: int, _frame: object) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.exit(EXIT_STOPPED)


def _checked_run(log: RunLog, desktop: dict[str, str], dry_run: bool) -> int:
    # Before anything is synced or written: a run without the settings it needs does nothing.
    try:
        require_run(load_settings(paths.CONFIG_PATH))
    except ValueError as err:
        log.write(f"couldn't read jobhunt's settings: {err}")
        return EXIT_NO_SETTINGS
    claude = find_claude(shutil.which, Path.home())
    if not claude:
        log.write("claude executable not found (PATH, ~/.local/bin, VS Code extension); exiting")
        return EXIT_NO_CLAUDE
    if dry_run:
        log.write("dry run: questions sync skipped")
    else:
        _report_and_sync(log)
    context = _read_context(log)
    if context is None:
        return EXIT_NO_SETTINGS
    if context["paused"]:
        log.write("paused: not starting claude")
        log.write(context["words"])
        return 0
    if context["capped"]:
        log.write(f"model: {context['capped']}")
    args = ["-p", context["prompt"], "--mcp-config", "tools/jobhunt/mcp-jobs.json"]
    args += ["--permission-mode", "bypassPermissions", "--model", context["model"]]
    log.write(f"claude: {claude}")
    log.write("args: " + " ".join(args))
    if dry_run:
        log.write("dry run: not starting claude")
        return 0
    return _run_claude_to_the_end(log, [claude, *args], desktop)


def _read_context(log: RunLog) -> dict | None:
    """This run's runbook copy and context, or None after logging why not."""
    stem = log.path.stem
    copy = paths.LOGS_DIR / f"{stem}.runbook.md"
    try:
        write_runbook_copy(paths.REPO_ROOT, copy)
        return prepare(paths.LOGS_DIR / f"{stem}.run.md", runbook=copy)
    except (ValueError, OSError) as err:  # ConfigError, Refused and NotesError are ValueErrors
        log.write(f"couldn't read jobhunt's settings: {err}")
        return None


def _run_claude_to_the_end(log: RunLog, argv: list[str], desktop: dict[str, str]) -> int:
    local_bin = str(Path.home() / ".local" / "bin")
    env = {**os.environ, **desktop}
    env["PATH"] = os.pathsep.join(p for p in (env.get("PATH"), local_bin) if p)
    send_notices(paths.REPO_ROOT, env, log.write)
    code = 1  # stays 1 if claude couldn't start
    try:
        code = run_claude(argv, paths.REPO_ROOT, env, log.path)
    except OSError as err:
        log.write(f"couldn't start claude: {err}")
    log.end(code)
    # After the end line, so a slow sync can't make the run look unfinished.
    _report_and_sync(log)
    send_notices(paths.REPO_ROOT, env, log.write)
    return code


def _add_brief(entry: NewEntry) -> None:
    brief = BriefPaths(state_dir=paths.BRIEF_STATE_DIR)
    append_entry(brief, entry, datetime.now().astimezone())


def _report_and_sync(log: RunLog) -> None:
    """Report unlisted records, then sync the questions. A failure is logged and never stops
    the run (the next one tries again)."""
    try:
        state = paths.STATE_DIR / "unlisted-records.json"
        report_unlisted(paths.JOB_SEARCH_DIR, state, log.write, _add_brief)
    except Exception as err:
        log.write(f"unlisted records check failed: {err}")
    try:
        files = default_files()
        with state_lock(files.lock):
            result = sync_brief(files, datetime.now().astimezone())
        log.write(f"questions sync: {json.dumps(result)}")
    except Exception as err:
        log.write(f"questions sync failed: {err}")
