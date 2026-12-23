"""Run the post-steps an update or undo needs (spec 7.3 step 4), logging each one.

Order: `setup sync <name>` per changed tool or package, `npm ci` + build of the console's
page, a running voice hub restarted, the setup health check, then the console
itself (only when everything before worked, so a broken update leaves the old
console up to offer Undo and Hand to Claude). A failing step is logged and the
rest still run; the result says whether all of them worked.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_console.updates.poststeps.plan import OWN_VENV_PACKAGES, PostPlan, plan_post_steps

Log = Callable[[str], None]
CONSOLE_WEB = Path("tools") / "console" / "web"
RESTART_CONSOLE_WORDS = (
    "Restart the console to run the new code: close it, then run console open "
    "(uv run --project tools/console --frozen --no-sync console open)."
)
SYNC_CONSOLE_WORDS = "First run: uv sync --frozen --project tools/console"


@dataclass(frozen=True)
class PostStepTools:
    """What the post-steps call; tests pass fakes.

    Attributes:
        run_command: Runs (argv, cwd, log) and returns the exit code.
        is_voice_running: True when a voice hub runs.
        restart_voice: Stops and starts the voice hub (raises on failure).
        restart_console: Asks for this console server's restart (re-syncing its packages
            first when passed True), which starts after the update's reply ends; None when
            nothing can restart it (the CLI), so the user is told how.
        setup_prefix: The command that runs the setup CLI, before its arguments.
    """

    run_command: Callable[[list[str], Path, Log], int]
    is_voice_running: Callable[[], bool]
    restart_voice: Callable[[], None]
    restart_console: Callable[[bool], None] | None
    setup_prefix: list[str]


class PostSteps:
    """Runs the post-steps for a set of changed paths."""

    def __init__(self, repo_root: Path, tools: PostStepTools) -> None:
        """
        Args:
            repo_root: The checkout the update changed.
            tools: The programs and restarts the steps use.
        """
        self._repo_root = repo_root
        self._tools = tools

    def run(self, changed_paths: list[str], log: Log) -> bool:
        """Run every step `changed_paths` calls for. Returns True when all of them worked."""
        if not changed_paths:
            return True
        plan = plan_post_steps(changed_paths)
        # A list, not a generator: every step runs even after one fails.
        is_ok = all([self._command(argv, cwd, log) for argv, cwd in self._commands(plan)])
        is_ok = self._restart_voice(plan, log) and is_ok
        if plan.other_tools:
            names = ", ".join(plan.other_tools)
            log(
                f"Changed: {names}. Restart any of them that run (their Claude tools "
                "reload when you restart Claude Code)."
            )
        is_ok = self._command([*self._tools.setup_prefix, "status"], self._repo_root, log) and is_ok
        self._restart_console(plan, is_ok, log)
        return is_ok

    def _commands(self, plan: PostPlan) -> list[tuple[list[str], Path]]:
        """The (argv, cwd) of each sync and build step, in order."""
        commands = [
            ([*self._tools.setup_prefix, "sync", name], self._repo_root)
            for name in plan.sync_tools
            if self._has_project(name)
        ]
        if plan.build_web:
            web = self._repo_root / CONSOLE_WEB
            commands += [(["npm", "ci"], web), (["npm", "run", "build"], web)]
        return commands

    def _has_project(self, name: str) -> bool:
        """False once an update or undo removed the tool: there is nothing left to sync."""
        parent = "packages" if name in OWN_VENV_PACKAGES else "tools"
        return (self._repo_root / parent / name / "pyproject.toml").is_file()

    def _command(self, argv: list[str], cwd: Path, log: Log) -> bool:
        log(f"> {' '.join(argv)}")
        code = self._tools.run_command(argv, cwd, log)
        if code != 0:
            log(f"That step failed (exit {code}).")
        return code == 0

    def _restart_voice(self, plan: PostPlan, log: Log) -> bool:
        if not plan.restart_voice or not self._tools.is_voice_running():
            return True
        log("Restarting Voice...")
        try:
            self._tools.restart_voice()
        except (OSError, RuntimeError) as error:
            log(f"Couldn't restart Voice: {error}")
            return False
        return True

    def _restart_console(self, plan: PostPlan, is_ok: bool, log: Log) -> None:
        if not is_ok:
            log("The console keeps running the old code until it restarts.")
            return
        restart = self._tools.restart_console
        if restart is None:
            if plan.sync_console:
                log(SYNC_CONSOLE_WORDS)
            log(RESTART_CONSOLE_WORDS)
            return
        log("Restarting the console; the page reconnects in a few seconds.")
        restart(plan.sync_console)
