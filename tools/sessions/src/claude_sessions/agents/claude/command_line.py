"""Whether Windows can start the CLI with these options: a command line there has a limit, and
the SDK passes the role prompt, with a named manager's instructions, as an argument.

The Linux and macOS limits (128 KB for one argument at the least) are out of reach.
"""

import json
import os
import subprocess

from claude_agent_sdk import ClaudeAgentOptions

IS_WINDOWS = os.name == "nt"
# CreateProcessW's, in UTF-16 units, the closing null included.
MAX_UNITS = 32_767
# For the CLI's own path, the ids and the SDK's fixed flags (about 700, plus a long path).
OTHER_ARGUMENTS_UNITS = 2_000
INSTRUCTIONS_WORDS = (
    "Its instructions are too long for Windows to start it. Shorten the manager's instructions "
    "in Settings > Named managers."
)
OTHER_WORDS = (
    "What it is told at its start is too long for Windows to start it. Shorten your list of "
    "read-only commands."
)


def length_refusal(options: ClaudeAgentOptions, has_instructions: bool) -> str | None:
    """Why the CLI can't be started with `options`, or None; always None off Windows.

    Args:
        options: The session's, from build_options.
        has_instructions: It is a named manager with instructions, which can be shortened.
    """
    if not IS_WINDOWS or _command_units(options) <= MAX_UNITS:
        return None
    return INSTRUCTIONS_WORDS if has_instructions else OTHER_WORDS


def _command_units(options: ClaudeAgentOptions) -> int:
    """At least the length of the command line, as Windows counts it.

    list2cmdline is what Popen quotes with there: it doubles backslashes before a quote.
    """
    prompt = options.system_prompt
    long_arguments = [
        str(prompt.get("append", "")) if isinstance(prompt, dict) else str(prompt or ""),
        options.settings or "",
        json.dumps({"mcpServers": options.mcp_servers}),
        ",".join(options.allowed_tools),
        ",".join(options.disallowed_tools),
        ",".join(options.tools) if isinstance(options.tools, list) else "",
    ]
    line = subprocess.list2cmdline(long_arguments)
    return len(line.encode("utf-16-le", "surrogatepass")) // 2 + OTHER_ARGUMENTS_UNITS
