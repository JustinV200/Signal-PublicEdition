"""Asks Claude one question about untrusted email, with nothing it could misuse.

The run gets no tools and no MCP servers (as mail-digest's reader does), so text in an
email can only change the words of an email to the owner. The init event is checked
before the answer is used.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from job_notices.paths import PROMPTS_DIR
from job_notices.text import one_line

MODEL = "sonnet"
MAX_BUDGET_USD = "1.00"
TIMEOUT_S = 240
# StructuredOutput is how --json-schema returns the answer.
ALLOWED_TOOLS = {"StructuredOutput"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EXTENSION_BINARY = Path("resources") / "native-binary" / "claude.exe"
# A parent Claude session's variables would make this act as its child.
SESSION_VARS = ("CLAUDECODE", "CLAUDE_PID", "MCP_CONNECTION_NONBLOCKING")
SESSION_PREFIXES = ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE", "CLAUDE_AGENT_SDK_")


class ModelProblem(RuntimeError):
    """Claude couldn't be run, or its answer can't be used."""


def ask(prompt_name: str, schema: dict, data: str) -> dict:
    """Claude's answer to prompts/<prompt_name>.md about `data`, in `schema`'s shape.

    Raises:
        ModelProblem: No claude, a timeout, a failed run or unexpected tools.
    """
    argv = [
        find_claude(), "-p", "--restricted",
        "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--tools", "", "--strict-mcp-config",
        "--append-system-prompt-file", str(PROMPTS_DIR / f"{prompt_name}.md"),
        "--json-schema", json.dumps(schema),
        "--model", MODEL, "--max-budget-usd", MAX_BUDGET_USD,
        "--disable-slash-commands", "--no-session-persistence",
        "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in SESSION_VARS and not k.startswith(SESSION_PREFIXES)
    }
    try:
        with tempfile.TemporaryDirectory() as empty_dir:
            done = subprocess.run(
                argv, input=data, cwd=empty_dir, env=env, capture_output=True,
                encoding="utf-8", errors="replace", timeout=TIMEOUT_S, creationflags=NO_WINDOW,
            )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as error:
        raise ModelProblem(f"claude didn't finish: {type(error).__name__}") from error
    return read_answer(done.stdout)


def read_answer(output: str) -> dict:
    """The structured answer in claude's stream-json output. Raises ModelProblem."""
    events = [event for line in output.splitlines() if (event := _event(line))]
    init = next((e for e in events if e.get("subtype") == "init"), None)
    if init is None:
        raise ModelProblem("claude didn't start (is it signed in?)")
    if set(init.get("tools") or []) - ALLOWED_TOOLS or init.get("mcp_servers"):
        raise ModelProblem("claude started with tools it shouldn't have")
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    answer = result.get("structured_output")
    if result.get("is_error") or not isinstance(answer, dict):
        # On an error, `result` is Claude Code's own message (e.g. not signed in).
        why = result.get("result") if result.get("is_error") else result.get("subtype")
        raise ModelProblem(f"claude gave no usable answer: {one_line(why, 200)}")
    return answer


def find_claude() -> str:
    """claude.exe on PATH, the native install, or the newest VS Code extension's.

    An npm claude.cmd doesn't count: cmd.exe would re-parse the schema's quotes.
    Raises ModelProblem when there's none.
    """
    on_path = shutil.which("claude.exe" if os.name == "nt" else "claude")
    if on_path:
        return on_path
    native = Path.home() / ".local" / "bin" / "claude.exe"
    if native.is_file():
        return str(native)
    extensions = (Path.home() / ".vscode" / "extensions").glob("anthropic.claude-code-*")
    bundled = [f for d in extensions if (f := d / EXTENSION_BINARY).is_file()]
    if not bundled:
        raise ModelProblem("claude.exe not found")
    return str(max(bundled, key=lambda f: f.stat().st_mtime))


def _event(line: str) -> dict:
    try:
        event = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return event if isinstance(event, dict) else {}
