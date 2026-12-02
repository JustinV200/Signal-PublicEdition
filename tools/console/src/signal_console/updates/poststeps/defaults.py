"""The real tools the post-steps use: the streamed runner, the voice hub, the setup CLI."""

from collections.abc import Callable
from pathlib import Path

from signal_console.hub import find_console_hub, find_hub, start_hub, stop_hub
from signal_console.setup_cli import default_prefix
from signal_console.updates.poststeps.commands import run_command
from signal_console.updates.poststeps.run import PostStepTools


def real_post_tools(
    repo_root: Path, state_dir: Path, restart_console: Callable[[bool], None] | None
) -> PostStepTools:
    """PostStepTools wired to the real programs.

    Args:
        repo_root: The checkout (where the setup CLI runs).
        state_dir: The console's .state folder (the hub it started).
        restart_console: The server's restarter, or None in the CLI.
    """

    def is_voice_running() -> bool:
        return find_console_hub(state_dir) is not None or find_hub() is not None

    def restart_voice() -> None:
        stop_hub(state_dir)
        start_hub(state_dir)

    return PostStepTools(
        run_command=run_command,
        is_voice_running=is_voice_running,
        restart_voice=restart_voice,
        restart_console=restart_console,
        setup_prefix=default_prefix(repo_root),
    )
