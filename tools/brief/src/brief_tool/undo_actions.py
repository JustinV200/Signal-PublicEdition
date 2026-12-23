"""The undo actions the brief builds for its own ops (revert a batch, reopen one item).

They're repo-relative Bash commands, like the README's, since sessions run at the
repo root. Each holds only an op id or a ref we made, never outside text.
"""

from typing import Any

REVERT_COMMAND = "uv run --project tools/brief --frozen brief revert {op}"
REOPEN_COMMAND = "uv run --project tools/brief --frozen brief reopen {ref}"


def revert_action(op: str) -> dict[str, Any]:
    """The undo action that reopens everything op `op` closed."""
    return {"tool": "Bash", "args": {"command": REVERT_COMMAND.format(op=op)}}


def reopen_action(ref: str) -> dict[str, Any]:
    """The undo action that reopens the one item `ref`."""
    return {"tool": "Bash", "args": {"command": REOPEN_COMMAND.format(ref=ref)}}
