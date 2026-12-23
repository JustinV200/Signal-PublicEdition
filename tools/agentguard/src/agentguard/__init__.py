"""agentguard: denies Agent tool calls that would silently inherit the parent's model,
or that name a model above the owner's model ceiling.

Run as `python -I -m agentguard.hook` from the tool's venv; it's a Claude Code
PreToolUse hook (matcher "Agent"), not a library. `agentguard.model_ceiling` is the
canonical ceiling module that every Claude-starting tool copies.
"""
