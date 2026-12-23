"""The fixed lists a model or effort pick is chosen from.

The console's pickers send an index into these lists, never a free string.
"""

# Claude Code's documented model aliases (code.claude.com/docs model-config).
MODEL_ALIASES: tuple[str, ...] = (
    "default",
    "best",
    "fable",
    "opus",
    "sonnet",
    "haiku",
    "opus[1m]",
    "sonnet[1m]",
    "opusplan",
)

# Effort levels a settings file accepts; `max` is session-only, so it isn't offered.
EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh")
