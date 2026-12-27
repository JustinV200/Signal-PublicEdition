"""The notice settings: `- Key: value` lines in the job-search runbook and profile."""

import re
from dataclasses import dataclass
from pathlib import Path

_LINE = re.compile(r"^- ([^:\n]+):[ \t]*(.*?)\s*$", re.M)
EMAIL_KEY = "Email to apply with"


@dataclass(frozen=True)
class Settings:
    """What to send.

    account: the address applications use, whose inbox holds the replies ("" when they're off).
    high_pay: a preferred job paying this much (top of its range) is a standout.
    rundown_days: days between rundowns; 0 turns them off.
    """

    account: str
    high_pay: int = 120_000
    rundown_days: int = 3
    weekly_total: bool = True
    reply_emails: bool = True


def load_settings(job_search_dir: Path) -> Settings:
    """Read runbook.md and, for the reply emails, the address in profile.md.

    An email whose line is missing is off: a runbook copied before these settings existed must
    not start sending mail, or passing new mail to Claude, because of an update.

    Raises:
        OSError: One of them can't be read.
        ValueError: The application email is needed but missing, or a number isn't one.
    """
    runbook = _lines(job_search_dir / "runbook.md")
    reply_emails = _yes(runbook, "Employer reply emails")
    account = ""
    if reply_emails:
        account = _lines(job_search_dir / "profile.md").get(EMAIL_KEY, "")
        if "@" not in account:
            raise ValueError(f"profile.md has no '{EMAIL_KEY}' address")
    return Settings(
        account=account,
        high_pay=_whole(runbook, "High pay from", Settings.high_pay),
        rundown_days=_whole(runbook, "Rundown email every N days", 0),
        weekly_total=_yes(runbook, "Weekly total email"),
        reply_emails=reply_emails,
    )


def _lines(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    values: dict[str, str] = {}
    for key, value in _LINE.findall(text):
        values.setdefault(key.strip(), value)  # the first line wins, as in setup
    return values


def _whole(lines: dict[str, str], key: str, default: int) -> int:
    raw = re.sub(r"[$,_ ]", "", lines.get(key, ""))
    if not raw:
        return default
    if not raw.isdigit():
        raise ValueError(f"runbook.md: '{key}' must be a whole number")
    return int(raw)


def _yes(lines: dict[str, str], key: str) -> bool:
    return lines.get(key, "no").lower() not in {"", "no", "false", "off"}
