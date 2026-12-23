"""Stops Claude Code acting on text inside the run context written to claude's stdin.

Email text reaches that context, and Claude Code expands some of it by itself. The lockdown
flags don't cover this: a file under claude's cwd still attaches. safe_json isn't used
because the mail lines hold visible `<untrusted_email_content>` tags it would escape away.

It has a twin in tools/scheduler (actions/untrusted.py, seal_prompt). The tools stay
standalone, so it's copied, not shared: change the two together.
"""

import re

# What Claude Code expands anywhere in a prompt by itself, before any tool call or hook: `@path`
# (attaches the file), `@server:resource`, `@agent-x`, and `ultrathink` (raises the effort).
# `ultracode` is sealed too, as a precaution: no effect of it was measured.
_PROMPT_TRIGGER = re.compile(r"@|u(?=ltra(?:think|code))", re.IGNORECASE)


def seal_prompt(message: str) -> str:
    """`message` with every prompt trigger's first character as its JSON escape (`@` -> \\u0040).

    Call it on the whole finished message right before it's sent, so no part can be missed.
    Outside text could otherwise attach a local file or raise the effort without any tool
    call. The JSON strings inside parse to the same text.

    Returns:
        The message, ready to send.
    """
    return _PROMPT_TRIGGER.sub(lambda found: f"\\u{ord(found[0]):04x}", message)
