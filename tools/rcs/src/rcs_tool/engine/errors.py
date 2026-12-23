"""EngineError: every gmcli failure as one of a few fixed messages.

gmcli's own error text never reaches an agent, a log or the brief: it can name
store paths and echo ids or queries back. Only the kind (picked from fixed
patterns of gmcli v1.2.0's messages, cmd/ and internal/gm/) and its fixed
message leave this module.
"""

from enum import StrEnum

# gmcli exit code for invalid usage (cmd/usage.go ExitCode).
USAGE_EXIT_CODE = 2


class EngineErrorKind(StrEnum):
    """Why a gmcli run failed."""

    MISSING = "missing"
    HASH_MISMATCH = "hash_mismatch"
    TIMEOUT = "timeout"
    BAD_OUTPUT = "bad_output"
    NOT_PAIRED = "not_paired"
    NEEDS_REPAIR = "needs_repair"
    PHONE_OFFLINE = "phone_offline"
    NOT_FOUND = "not_found"
    BAD_REQUEST = "bad_request"
    FAILED = "failed"


MESSAGES: dict[EngineErrorKind, str] = {
    EngineErrorKind.MISSING: "gmcli isn't installed where rcs.toml says (see tools/rcs/README.md).",
    EngineErrorKind.HASH_MISMATCH: (
        "gmcli's SHA-256 doesn't match rcs.toml, so rcs refuses to run it. "
        "Rebuild the pinned version (tools/rcs/README.md)."
    ),
    EngineErrorKind.TIMEOUT: "gmcli took too long and was stopped.",
    EngineErrorKind.BAD_OUTPUT: "gmcli returned output rcs couldn't read.",
    EngineErrorKind.NOT_PAIRED: (
        "Texts aren't paired with the owner's phone yet. They run `rcs pair` at the PC; "
        "you can't do it for them."
    ),
    EngineErrorKind.NEEDS_REPAIR: (
        "The pairing with the owner's phone has expired. They run `rcs pair` at the PC; "
        "you can't do it for them."
    ),
    EngineErrorKind.PHONE_OFFLINE: "The owner's phone isn't reachable right now.",
    EngineErrorKind.NOT_FOUND: "No conversation or message with that id.",
    EngineErrorKind.BAD_REQUEST: "gmcli rejected the request (a bad id or search syntax).",
    EngineErrorKind.FAILED: "gmcli failed. See tools/rcs/.state/daemon.log or run `rcs status`.",
}

# Checked in order: "re-run `gmcli auth`" also contains "run `gmcli auth`".
_STDERR_PATTERNS: tuple[tuple[str, EngineErrorKind], ...] = (
    ("logged out", EngineErrorKind.NEEDS_REPAIR),
    ("logged-out", EngineErrorKind.NEEDS_REPAIR),
    ("re-run `gmcli auth`", EngineErrorKind.NEEDS_REPAIR),
    ("no paired device", EngineErrorKind.NOT_PAIRED),
    ("run `gmcli auth` first", EngineErrorKind.NOT_PAIRED),
    ("not responding", EngineErrorKind.PHONE_OFFLINE),
    ("no conversation with id", EngineErrorKind.NOT_FOUND),
    ("no message with id", EngineErrorKind.NOT_FOUND),
    ("fts search", EngineErrorKind.BAD_REQUEST),
)


class EngineError(Exception):
    """A gmcli run failed. str(error) is the kind's fixed message.

    Attributes:
        kind: Why it failed.
    """

    def __init__(self, kind: EngineErrorKind) -> None:
        """Args: kind: why the run failed."""
        super().__init__(MESSAGES[kind])
        self.kind = kind


def classify_failure(exit_code: int, stderr: str) -> EngineErrorKind:
    """The kind of a gmcli run that exited nonzero.

    Args:
        exit_code: gmcli's exit code.
        stderr: What it printed on stderr (only matched, never kept).

    Returns:
        The matching kind, BAD_REQUEST for a usage error, else FAILED.
    """
    lowered = stderr.lower()
    for pattern, kind in _STDERR_PATTERNS:
        if pattern in lowered:
            return kind
    if exit_code == USAGE_EXIT_CODE:
        return EngineErrorKind.BAD_REQUEST
    return EngineErrorKind.FAILED
