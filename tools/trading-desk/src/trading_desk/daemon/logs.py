"""setup_logging: the daemon's rotating log file in LOGS_DIR, secrets masked (spec 9, 13).

Copied from analysis-chamber's daemon (standalone-tools rule), plus redaction: every
configured secret (Settings.secret_values()) is masked (config.mask_secrets) in the line,
tracebacks included, so a key that slips into an error message never reaches the file.
"""

import logging
from collections.abc import Iterable
from logging.handlers import RotatingFileHandler
from pathlib import Path

from trading_desk.config import mask_secrets

LOG_FILE_NAME = "daemon.log"
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 5
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class RedactingFormatter(logging.Formatter):
    """A Formatter that masks each secret in the finished line."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__(LOG_FORMAT)
        self._secrets = tuple(secrets)

    def format(self, record: logging.LogRecord) -> str:
        """The formatted line (message and traceback) with every secret masked."""
        return mask_secrets(super().format(record), self._secrets)


def setup_logging(log_dir: Path, secrets: Iterable[str]) -> Path:
    """Send INFO and above from every logger to a rotating file.

    Callable again: a later call replaces the earlier handler, so main() can open the log
    before the config (with no secrets known yet) and re-open it masking them once loaded.

    Args:
        log_dir: Created if missing.
        secrets: Values to mask (Settings.secret_values()).

    Returns:
        The log file's path.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / LOG_FILE_NAME
    handler = RotatingFileHandler(
        path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(RedactingFormatter(secrets))
    root = logging.getLogger()
    for old in [h for h in root.handlers if isinstance(h.formatter, RedactingFormatter)]:
        root.removeHandler(old)
        old.close()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    return path
