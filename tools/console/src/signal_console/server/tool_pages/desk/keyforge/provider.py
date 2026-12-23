"""The KeyForge page's data: `keyforge check`'s summary line and the output folder's CSVs.

`view` builds the model, adapters and output blocks. The model and adapter facts come from
the tool's own check (it imports no torch, so it answers fast); the output listing is read
here. Each read after the first writes a row for every CSV that is new or changed.
"""

from typing import Any

from signal_console.server.tool_pages.desk._shared import (
    count_lines,
    list_files,
    parse_summary,
    repo_path,
)
from signal_console.server.tool_pages.frame import (
    CliResult,
    ProviderContext,
    ToolReadError,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.read_cache import MinuteCache

TOOL = "keyforge"
OUTPUT_FOLDER = ("tools", "keyforge", "output")
CONFIG_FILE = ("tools", "keyforge", ".state", "keyforge.toml")
MAX_FILES = 200
# A CSV bigger than this isn't read for its row count (the page shows no count for it).
MAX_ROW_COUNT_BYTES = 20 * 1024 * 1024
MAX_ACTIVITY_ROWS = 10
MODEL_FILES = ("best_model.pt", "cont_stats.json")
ADAPTER_KEYS = ("name", "bytes", "modified")


def read_check(summary: dict[str, Any] | None) -> dict[str, Any]:
    """`summary` when it carries the model facts.

    Raises:
        ToolReadError: There is no summary, or it is a config error (it has no `model_dir`),
            which the page shows with the check's words, fix and command.
    """
    if summary is None:
        raise ToolReadError("keyforge check printed nothing the console can read")
    if "model_dir" not in summary:
        raise ToolReadError(
            str(summary.get("words", "keyforge check failed")),
            summary.get("fix"),
            summary.get("command"),
        )
    return summary


def _size(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class KeyforgeProvider:
    """Provides the KeyForge page."""

    tool = TOOL

    def __init__(self) -> None:
        # (name, modified) of each CSV last served; None until the first read.
        self._seen: set[tuple[str, str]] | None = None
        # `keyforge check` once a minute, shared by the page poll and the tab badge.
        self._check_cache: MinuteCache[CliResult] = MinuteCache()

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.2 view.

        Raises:
            ToolReadError: `keyforge check` printed nothing readable, or its config is wrong.
        """
        result = await self._check_cache.get(
            ctx.now(), lambda: run_tool_cli(tool_argv(TOOL, TOOL, "check"))
        )
        summary = read_check(parse_summary(result.stdout))
        files = summary.get("model_files")
        files = files if isinstance(files, dict) else {}
        adapters = summary.get("adapters")
        output = _output(ctx)
        self._record_new_files(ctx, output["files"])
        return {
            "check": {
                "ok": result.code == 0,
                "words": str(summary.get("words", "")),
                "fix": summary.get("fix"),
            },
            "model_dir": str(summary["model_dir"]),
            "users_dir": str(summary.get("users_dir", "")),
            "model_files": {name: _size(files.get(name)) for name in MODEL_FILES},
            "tokenizer_cached": summary.get("tokenizer_cached") is True,
            "adapters": [
                {key: item.get(key) for key in ADAPTER_KEYS}
                for item in (adapters if isinstance(adapters, list) else [])
                if isinstance(item, dict)
            ],
            "output": output,
        }

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The 2.2 advanced part: the output folder and the config file."""
        config = ctx.repo_root.joinpath(*CONFIG_FILE)
        return {
            "output_dir": str(ctx.repo_root.joinpath(*OUTPUT_FOLDER)),
            "config_file": str(config),
            "config_present": config.is_file(),
        }

    def _record_new_files(self, ctx: ProviderContext, files: list[dict[str, Any]]) -> None:
        """Write a row for each CSV new or changed since the last read (the first is a baseline)."""
        if self._seen is not None:
            fresh = [f for f in files if (f["name"], f["modified"]) not in self._seen]
            for file in fresh[:MAX_ACTIVITY_ROWS]:
                rows = file["rows"]
                words = f"{file['name']} written" + (f" ({rows} keystrokes)" if rows else "")
                ctx.activity.record("written", words)
        self._seen = {(f["name"], f["modified"]) for f in files}


def _output(ctx: ProviderContext) -> dict[str, Any]:
    """The newest CSVs in the output folder, each with its row count (the lines less the header)."""
    folder = ctx.repo_root.joinpath(*OUTPUT_FOLDER)
    files, total = list_files(folder, ".csv", MAX_FILES)
    for file in files:
        lines = count_lines(folder / file["name"], MAX_ROW_COUNT_BYTES)
        file["rows"] = None if lines is None else max(0, lines - 1)
    return {"dir": repo_path(ctx.repo_root, folder), "total": total, "files": files}


PROVIDER = KeyforgeProvider()
