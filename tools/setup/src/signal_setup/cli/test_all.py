"""`setup test-all`: run every set-up tool's and package's pytest suite, then print a table.

Each suite runs as `uv run --project <dir> --frozen pytest -q`, one after another, with its
own folder as the working directory (else pytest would collect the whole repo). A tool that
isn't set up here (or isn't for this OS) is listed as skipped, so its missing venv never
counts as a failure; every package under packages/ runs. A suite that fails or times out
shows its last output lines under the table and makes the exit code 1.

`--scratch DIR` points each suite's venv at DIR/<name> (UV_PROJECT_ENVIRONMENT), for when a
live MCP server holds a tool's own .venv open (Windows can't replace files in use).
"""

import os
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_setup import detect, platforms, registry

PASS, FAIL, SKIP = "pass", "FAIL", "skipped"
SUITE_TIMEOUT_S = 900
TAIL_LINES = 15
TIMED_OUT = 124

# (argv, cwd, env overrides) -> (exit code, combined output)
Runner = Callable[[list[str], Path, dict[str, str]], tuple[int, str]]


@dataclass(frozen=True)
class Target:
    """One suite: its table name, its folder (relative to the repo root) and why it's skipped."""

    name: str
    folder: str
    skip_reason: str = ""


@dataclass(frozen=True)
class Row:
    """One table row: the target, its result (PASS, FAIL or SKIP), seconds taken and a note."""

    target: Target
    result: str
    seconds: float = 0.0
    note: str = ""


def _has_tests(root: Path, folder: str) -> bool:
    """True when `folder` is a uv project with a test file (test_*.py or *_test.py) under
    tests/. A stale tests/__pycache__ alone doesn't count: pytest would collect nothing."""
    tests = root / folder / "tests"
    if not (root / folder / "pyproject.toml").is_file():
        return False
    return any(tests.rglob("test_*.py")) or any(tests.rglob("*_test.py"))


def collect_targets(root: Path, set_up_ids: set[str]) -> list[Target]:
    """Every tool with tests (skipped unless set up and for this OS), then every package.

    Args:
        root: The repo root.
        set_up_ids: Ids of the tools that read as set up.
    """
    platform = platforms.current()
    targets = []
    for tool in registry.load():
        folder = f"tools/{tool.id}"
        if not _has_tests(root, folder):
            continue  # nothing to run (agents, copytone, ...)
        reason = ""
        if not platforms.is_supported(tool, platform):
            reason = "not on this OS"
        elif tool.id not in set_up_ids:
            reason = "not set up"
        targets.append(Target(tool.id, folder, reason))
    packages = sorted(p.name for p in (root / "packages").glob("*") if p.is_dir())
    targets += [
        Target(f"pkg:{n}", f"packages/{n}") for n in packages if _has_tests(root, f"packages/{n}")
    ]
    return targets


def subprocess_runner(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    """Run `argv` and return (exit code, stdout + stderr); a timeout gives TIMED_OUT."""
    # Own process group, so a timeout can kill pytest too, not just uv.
    group = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env={**os.environ, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **group,
        )
    except FileNotFoundError as error:  # uv isn't installed
        return 127, str(error)
    try:
        output, _ = proc.communicate(timeout=SUITE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        proc.communicate()  # reap it and drain the pipe
        return TIMED_OUT, f"timed out after {SUITE_TIMEOUT_S}s"
    return proc.returncode, output


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the process and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        os.killpg(proc.pid, signal.SIGKILL)


def _run_one(root: Path, target: Target, runner: Runner, scratch: Path | None) -> Row:
    """Run one suite (or note its skip) and time it."""
    if target.skip_reason:
        return Row(target, SKIP, note=target.skip_reason)
    argv = ["uv", "run", "--project", ".", "--frozen", "pytest", "-q"]
    env = (
        {"UV_PROJECT_ENVIRONMENT": str(scratch / target.name.replace(":", "-"))} if scratch else {}
    )
    started = time.monotonic()
    code, output = runner(argv, root / target.folder, env)
    seconds = time.monotonic() - started
    if code == 0:
        return Row(target, PASS, seconds)
    tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
    return Row(target, FAIL, seconds, tail)


def format_table(rows: list[Row]) -> str:
    """The results as an aligned table, then each failure's output tail."""
    width = max((len(r.target.name) for r in rows), default=4)
    ran = [
        f"{r.target.name:{width}}  {r.result:7}  {r.seconds:6.1f}s"
        for r in rows
        if r.result != SKIP
    ]
    skipped = [f"{r.target.name:{width}}  {SKIP:7}  {r.note}" for r in rows if r.result == SKIP]
    lines = ran + skipped
    counts = {k: sum(r.result == k for r in rows) for k in (PASS, FAIL, SKIP)}
    lines.append(f"\n{counts[PASS]} passed, {counts[FAIL]} failed, {counts[SKIP]} skipped")
    for row in rows:
        if row.result == FAIL:
            lines.append(f"\n--- {row.target.name} ---\n{row.note}")
    return "\n".join(lines)


def run_all(
    root: Path,
    runner: Runner = subprocess_runner,
    scratch: Path | None = None,
    set_up_ids: set[str] | None = None,
) -> int:
    """Run every suite, print the table and return 1 if any failed, else 0.

    Args:
        root: The repo root.
        runner: Runs a command; tests pass a fake.
        scratch: A folder to put each suite's venv in, instead of the project's own.
        set_up_ids: The set-up tools' ids; None finds them from progress and the machine.
    """
    scratch = scratch.resolve() if scratch else None  # each suite runs from its own cwd
    if set_up_ids is None:
        set_up_ids = detect.set_up_tools(root)
    rows = []
    for target in collect_targets(root, set_up_ids):
        row = _run_one(root, target, runner, scratch)
        print(f"{target.name}: {row.result}", flush=True)  # progress while the long suites run
        rows.append(row)
    print("\n" + format_table(rows))
    return int(any(r.result == FAIL for r in rows))
