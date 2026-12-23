"""Open KeyForge's window: `keyforge app`, started detached by the console server.

The Tk window loads the model once and stays open, so the console starts it and moves on.
It starts only when `keyforge check` says the model files are in place.
"""

import os

from signal_console.launch import clean_env, spawn_detached
from signal_console.server.tool_pages.desk._shared import parse_summary
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

APP_LOG = ("tools", "keyforge", ".state", "app.log")
MODEL_MISSING_WORDS = "put the model files in place first"


class NotReady(ToolReadError):
    """The check refused: the window can't open yet (the route answers 409)."""


async def open_window(ctx: ProviderContext) -> None:
    """Start `keyforge app` detached, its output going to .state/app.log.

    Raises:
        NotReady: `keyforge check` failed (the model files are missing, or the config is wrong).
        ToolReadError: The check timed out, or the window couldn't be started.
    """
    result = await run_tool_cli(tool_argv("keyforge", "keyforge", "check"))
    if result.code != 0:
        summary = parse_summary(result.stdout) or {}
        words = str(summary.get("words") or last_line(result.stderr) or "keyforge check failed")
        raise NotReady(MODEL_MISSING_WORDS if "model_dir" in summary else words)
    log_path = ctx.repo_root.joinpath(*APP_LOG)
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("ab") as log_file:
            spawn_detached(
                tool_argv("keyforge", "keyforge", "app"),
                ctx.repo_root,
                log_file,
                clean_env(os.environ),
            )
    except OSError as error:
        raise ToolReadError(f"couldn't start the window: {error.strerror or error}") from error
