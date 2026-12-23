"""mail_digest.assignment_check: checker v2, the on-demand read of the owner's course sites.

See README.md. The public API is the CLI entry point, run_check with its CheckDeps (for
tests and other callers), and the config loader, which the mail digest reads too.
"""

from mail_digest.assignment_check.check_config import (
    CheckConfigError,
    MissingConfigError,
    load_check_config,
)
from mail_digest.assignment_check.cli import main
from mail_digest.assignment_check.courses import CheckConfig
from mail_digest.assignment_check.run import CheckDeps, CheckOutcome, run_check

__all__ = [
    "CheckConfig",
    "CheckConfigError",
    "CheckDeps",
    "CheckOutcome",
    "load_check_config",
    "MissingConfigError",
    "main",
    "run_check",
]
