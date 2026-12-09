"""The daemon log: secret redaction (config.mask_secrets, RedactingFormatter) and a bad
config still reaching the file."""

import logging
import sys

import pytest

from trading_desk.config import ConfigError, mask_secrets
from trading_desk.daemon import run
from trading_desk.daemon.logs import LOG_FILE_NAME, RedactingFormatter

KEY = "SECRETKEY123"


def _record(message: str, *, with_traceback: bool) -> logging.LogRecord:
    """A log record; with_traceback attaches an exception whose message holds KEY."""
    exc_info = None
    if with_traceback:
        try:
            raise ValueError(f"auth failed for {KEY}")
        except ValueError:
            exc_info = sys.exc_info()
    return logging.LogRecord("t", logging.ERROR, __file__, 1, message, None, exc_info)


@pytest.mark.parametrize(
    ("message", "secrets", "with_traceback", "masked"),
    [
        (f"key={KEY} ok", [KEY], False, "key=*** ok"),
        # A secret inside a longer one: the longer is masked whole, no "SECRET***" left over.
        (f"url=x/{KEY}/y", ["KEY", f"x/{KEY}/y"], False, "url=***"),
        ("nothing secret", [""], False, "nothing secret"),  # an empty secret is ignored
        ("call failed", [KEY], True, "call failed"),
    ],
)
def test_secrets_are_masked(message, secrets, with_traceback, masked):
    if not with_traceback:
        assert mask_secrets(message, secrets) == masked
    line = RedactingFormatter(secrets).format(_record(message, with_traceback=with_traceback))
    assert masked in line
    assert all(secret not in line for secret in secrets if secret)
    if with_traceback:
        assert "auth failed for ***" in line


def test_bad_config_still_lands_in_the_daemon_log(tmp_path, monkeypatch):
    # Under pythonw stderr is gone, so the log file is the only trace of a bad config.
    def bad_config():
        raise ConfigError("config: pack.token_cap must be an integer")

    monkeypatch.setattr(run, "LOGS_DIR", tmp_path)
    monkeypatch.setattr(run, "load_settings", bad_config)
    try:
        assert run.main() == 1
    finally:
        # Drop main()'s file handler so later tests don't log into tmp_path.
        root = logging.getLogger()
        for handler in [h for h in root.handlers if isinstance(h.formatter, RedactingFormatter)]:
            root.removeHandler(handler)
            handler.close()
    assert "config error: config: pack.token_cap" in (tmp_path / LOG_FILE_NAME).read_text()
