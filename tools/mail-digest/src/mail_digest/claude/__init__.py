"""mail_digest.claude: builds, runs and checks one locked-down claude process."""

from mail_digest.claude.command import build_command, edit_rules
from mail_digest.claude.context import build_context, target_lines
from mail_digest.claude.deny_retry import run_denying_unknown
from mail_digest.claude.fields import clean_sentence, is_safe_to_speak, slugify
from mail_digest.claude.init_check import init_problems
from mail_digest.claude.launcher import (
    CLAUDE_NAME,
    ClaudeNotFoundError,
    ClaudeRun,
    LaunchOptions,
    find_claude,
    read_events,
    run_claude,
)
from mail_digest.claude.lockdown import (
    DIGEST_LOCKDOWN,
    DISALLOWED_TOOLS,
    Lockdown,
)
from mail_digest.claude.prompt import compose_prompt
from mail_digest.claude.result import (
    Explanation,
    RunResult,
    SuspiciousEmail,
    parse_result,
    run_cost,
    structured_output,
)
from mail_digest.claude.schema import array_of, closed_object, output_schema

__all__ = [
    "CLAUDE_NAME",
    "DIGEST_LOCKDOWN",
    "DISALLOWED_TOOLS",
    "ClaudeNotFoundError",
    "ClaudeRun",
    "Explanation",
    "LaunchOptions",
    "Lockdown",
    "RunResult",
    "SuspiciousEmail",
    "array_of",
    "build_command",
    "build_context",
    "clean_sentence",
    "is_safe_to_speak",
    "closed_object",
    "compose_prompt",
    "edit_rules",
    "find_claude",
    "init_problems",
    "output_schema",
    "parse_result",
    "read_events",
    "run_claude",
    "run_cost",
    "run_denying_unknown",
    "slugify",
    "structured_output",
    "target_lines",
]
