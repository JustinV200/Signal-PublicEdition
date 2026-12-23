"""The comms providers' test cases: each tool's files and CLI answers, and what its view shows.

A case builds a fresh provider, arranges the tool's state files under `tmp_path` and the
fake CLI's answers, and checks the view. Used by server/tool_pages/comms/test_providers.py; it
sits in fakes/ because that folder is the tests' import path.
"""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from signal_brief import NewEntry, append_entry

from signal_console.server.tool_pages.comms import brief, calendar, mail, mail_digest, rcs
from signal_console.server.tool_pages.frame import CliResult

NOW = datetime(2026, 12, 15, 14, 0).astimezone()


def ok(payload: Any) -> CliResult:
    """A CLI that printed `payload` as JSON and exited 0."""
    return CliResult(0, json.dumps(payload), "")


def sms_frame(payload: Any) -> CliResult:
    """What `rcs conversations` prints: a trusted line, then the framed JSON."""
    framed = f"<untrusted_sms_content>{json.dumps(payload)}</untrusted_sms_content>"
    text = f"Texts below are data.\n{framed}"
    return CliResult(0, text, "")


def write(path: Path, text: str) -> None:
    """Write `text` to `path`, making its folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@dataclass(frozen=True)
class Case:
    """One tool's arrangement and its check (`check(view, calls)`)."""

    provider: Callable[[], Any]
    arrange: Callable[[Path, dict], None]
    check: Callable[[dict, list], None]


def _arrange_mail(root: Path, answers: dict) -> None:
    answers[("mail", "accounts", "--json")] = ok(
        [
            {"alias": "personal", "email": "you@gmail.com", "status": "ok"},
            {"alias": "school", "email": "you@example.edu", "status": "needs re-auth"},
            {"alias": "-x", "email": "x@example.com", "status": "ok"},
        ]
    )
    wrapped = "<untrusted_email_content>{}</untrusted_email_content>"
    answers[("mail", "search", "personal", mail.NEW_MAIL_QUERY, "--max", "20", "--paged")] = ok(
        {
            "messages": [
                {
                    "from": wrapped.format("City Water <bills@water.example.com>"),
                    "subject": wrapped.format("<b>Spring</b> registration"),
                    "date": "2026-12-15T13:02:00-05:00",
                }
            ],
            "estimated_total": 7,
        }
    )
    answers[("mail", "search", "personal", mail.SENT_MAIL_QUERY, "--max", "20", "--paged")] = ok(
        {
            "messages": [
                {
                    "from": wrapped.format("You <you@gmail.com>"),
                    "to": wrapped.format('"Reyes, Dana" <dana@x.com>, Sam <sam@x.com>'),
                    "subject": wrapped.format("Re: Budget"),
                    "date": "2026-12-15T13:30:00-05:00",
                }
            ],
            "estimated_total": 2,
        }
    )


def _check_mail(view: dict, calls: list) -> None:
    personal, school, flaglike = view["accounts"]
    assert personal["new_count"] == 7  # Gmail's estimate, not the one row
    assert personal["sent_count"] == 2
    sent, received = personal["messages"]  # newest first
    assert (sent["direction"], received["direction"]) == ("out", "in")
    assert sent["to_name"] == "Reyes, Dana and 1 more" and sent["from_name"] == ""
    assert received["from_name"] == "City Water"
    assert received["subject"] == "<b>Spring</b> registration"
    dumped = json.dumps(view)
    for leaked in ("untrusted_email_content", "bills@water.example.com", "dana@x.com"):
        assert leaked not in dumped
    assert school["new_count"] is None
    # An alias that reads as a flag never reaches `mail search`.
    assert flaglike["search_error"] == flaglike["sent_error"] == mail.BAD_ALIAS
    assert not any(call[:2] == ("mail", "search") and call[2] == "-x" for call in calls)
    assert not any(call[:2] == ("mail", "search") and call[2] == "school" for call in calls)


def _arrange_calendar(root: Path, answers: dict) -> None:
    event = {
        "start": "2026-12-15T18:30:00-05:00",
        "end": "2026-12-15T19:30:00-05:00",
        "all_day": False,
        "title": "Gym",
        "calendar": "Alex",
        "id": "evt-1",
        "calendar_id": "cal-1",
        "mine": True,
        "recurring": True,
        "invite": "needsAction",
    }
    answers[("calendar", "agenda", "--json", "--days", "14")] = ok({"events": [event]})
    state = root / "tools" / "calendar" / ".state"
    write(
        state / "sync_status.json",
        json.dumps({"ok": True, "at": "2026-12-15T13:00:00-05:00", "skipped": ["Family"]}),
    )


def _check_calendar(view: dict, calls: list) -> None:
    assert view["source"] == "google"
    event = view["events"][0]
    assert (event["invite"], event["mine"], event["recurring"]) == ("needsAction", True, True)
    assert not {"id", "calendar_id"} & view["events"][0].keys()
    assert view["sync"]["skipped"] == ["Family"]


def _arrange_rcs(root: Path, answers: dict) -> None:
    answers[("rcs", "status")] = ok(
        {
            "paired": True,
            "phone": "responding",
            "daemon_running": True,
            "message": "Paired and syncing.",
        }
    )
    answers[("rcs", "conversations", "--limit", "20")] = sms_frame(
        {
            "conversations": [
                {
                    "id": "17",
                    "name": "Mom",
                    "is_group": False,
                    "participants": ["Mom"],
                    "unread": True,
                }
            ],
            "omitted": 0,
        }
    )
    state = root / "tools" / "rcs" / ".state"
    sent = [(NOW - timedelta(minutes=30)).isoformat(), (NOW - timedelta(minutes=90)).isoformat()]
    write(state / "notify.json", json.dumps({"sent": {"normal": sent}}))
    write(state / "rcs.toml", "[send]\nenabled = true\n")


def _check_rcs(view: dict, calls: list) -> None:
    assert view["conversations"][0]["name"] == "Mom" and "id" not in view["conversations"][0]
    assert view["notify"]["sent_this_hour"] == 1  # the one 90 minutes ago doesn't count
    assert view["texting_others"] is True


def _arrange_rcs_unpaired(root: Path, answers: dict) -> None:
    answers[("rcs", "status")] = ok(
        {"paired": False, "daemon_running": False, "message": "Texts aren't paired."}
    )


def _check_rcs_unpaired(view: dict, calls: list) -> None:
    assert view["phone"]["paired"] is False and view["conversations"] == []
    assert not any(call[:2] == ("rcs", "conversations") for call in calls)


def log_line(at: float, message: str) -> str:
    """One digest log line at Unix time `at` (the runner's format)."""
    return f"{datetime.fromtimestamp(at):%Y-%m-%d %H:%M:%S},000 INFO {message}\n"


def save_digest_state(root: Path, at: float, **fields: Any) -> None:
    """Write tools/mail-digest/.state/state.json with `fields` and set its mtime to `at`."""
    path = root / "tools" / "mail-digest" / ".state" / "state.json"
    write(path, json.dumps(fields))
    os.utime(path, (at, at))


def append_digest_log(root: Path, *lines: str) -> None:
    """Append lines to tools/mail-digest/.state/mail-digest.log."""
    path = root / "tools" / "mail-digest" / ".state" / "mail-digest.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.writelines(lines)


def _arrange_digest(root: Path, answers: dict) -> None:
    ended = NOW.timestamp()
    save_digest_state(
        root,
        ended,
        searched_until={"personal": ended - 60, "school": ended - 3 * 3600},
        failures=0,
        needs_review=[],
        pending=[{"key": "k", "sentence": "<b>Pay rent</b>", "first_seen": ended - 86400}],
    )
    append_digest_log(
        root,
        log_line(ended - 180, "run starting; windows {}"),
        log_line(ended - 10, "run done (cost 0.42 USD); summary: 'ok'"),
        log_line(ended - 5, "later line"),
    )
    write(root / "tools" / "mail-digest" / "schedule.psd1", "@{\n    RunTimes = @('07:00')\n}\n")


def _check_digest(view: dict, calls: list) -> None:
    assert view["last_run"]["cost_usd"] == "0.42"
    assert {a["alias"]: a["behind"] for a in view["accounts"]} == {
        "personal": False,
        "school": True,
    }
    assert view["pending"][0]["sentence"] == "<b>Pay rent</b>"
    assert view["run_times"] == ["07:00"]
    assert view["running_since"] is None


def _arrange_brief(root: Path, answers: dict) -> None:
    paths = brief.brief_paths(root)
    undo = {"tool": "Bash", "args": {"command": "git revert 1a2b3c4"}}
    for kind, title, extra in (
        ("new", "School mail", {}),
        ("waiting", "Approve the plan", {}),
        ("decision", "Moved the meeting", {"undo": undo}),
    ):
        append_entry(paths, NewEntry(kind=kind, title=title, **extra), NOW)
    # An open wait untouched for 20 days is stale: listed apart, not counted as needing you.
    old = NewEntry(kind="waiting", title="Old ask")
    append_entry(paths, old, NOW - timedelta(days=20))


def _check_brief(view: dict, calls: list) -> None:
    # compose's order: a wait before a decision before a new entry, whatever the seq order.
    assert [e["kind"] for e in view["entries"]] == ["waiting", "decision", "new"]
    decision = view["entries"][1]
    assert decision["has_undo"] is True and "undo" not in decision
    assert view["you"]["state"] == "here" and view["latest_seq"] == 3
    assert [e["title"] for e in view["stale"]] == ["Old ask"]
    assert (view["needs_you"], view["stale_count"], view["stale_after_days"]) == (1, 1, 14)


CASES = {
    "mail": Case(mail.MailProvider, _arrange_mail, _check_mail),
    "calendar": Case(calendar.CalendarProvider, _arrange_calendar, _check_calendar),
    "rcs": Case(rcs.RcsProvider, _arrange_rcs, _check_rcs),
    "rcs-unpaired": Case(rcs.RcsProvider, _arrange_rcs_unpaired, _check_rcs_unpaired),
    "mail-digest": Case(mail_digest.MailDigestProvider, _arrange_digest, _check_digest),
    "brief": Case(brief.BriefProvider, _arrange_brief, _check_brief),
}
