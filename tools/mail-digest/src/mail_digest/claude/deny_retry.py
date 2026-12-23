"""A run that stopped only on unknown tools is started once more with them denied.

A tool the lockdown doesn't list (a mail server gained one) would otherwise refuse
every run. The first run is killed at init, before the model's first turn, and the
second goes through the same init check, so a model turn still only follows an init
event that matches the lockdown exactly.
"""

import logging
from collections.abc import Callable
from dataclasses import replace

from mail_digest.claude.command import with_denied
from mail_digest.claude.launcher import ClaudeRun, LaunchOptions, run_claude

log = logging.getLogger(__name__)


def run_denying_unknown(
    argv: list[str],
    stdin_text: str,
    options: LaunchOptions,
    run: Callable[[list[str], str, LaunchOptions], ClaudeRun] = run_claude,
) -> ClaudeRun:
    """run_claude, then once more with any unknown tools denied. Never a third run.

    Returns the second run with denied_tools set when it finished without an error.
    A tool still listed despite the deny is a failed run. Raises what run raises.
    """
    first = run(argv, stdin_text, options)
    if not first.unknown_tools:
        return first
    names = first.unknown_tools
    log.warning("claude listed unknown tools %r; starting again with them denied", names)
    second = run(with_denied(argv, names), stdin_text, options)
    if second.unknown_tools:
        error = f"lockdown check failed: {', '.join(second.unknown_tools)} can't be denied"
        return replace(second, result=None, error=error)
    return second if second.error else replace(second, denied_tools=names)
