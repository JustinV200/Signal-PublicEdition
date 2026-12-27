"""Finds employers' replies in the inbox and emails the owner what each one needs.

Two model calls, both without tools (model.py): one sorts the new mail, then one per
real reply writes the prep notes. The mail searches and every send are code.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from job_notices.reports import Email
from job_notices.state import State
from job_notices.text import no_links, one_line, unwrap
from job_notices.tracker import Job

FIRST_LOOKBACK_S = 14 * 24 * 3600
OVERLAP_S = 3600
MAX_PER_RUN = 10
MAX_CONTEXT_CHARS = 20_000
KINDS = {
    "interview": "Interview",
    "assessment": "Assessment",
    "info_request": "Needs something from you",
    "offer": "Offer",
    "rejection": "Rejection",
    "other": "Reply",
}
_TEXT = {"type": "string"}
_LIST = {"type": "array", "items": _TEXT}
SORT_SCHEMA = {
    "type": "object",
    "properties": {
        "replies": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": _TEXT,
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "company": _TEXT,
                },
                "required": ["id", "kind", "company"],
            },
        }
    },
    "required": ["replies"],
}
# Prep sections in email order: schema key -> heading.
SECTIONS = {
    "to_do": "WHAT TO DO NOW",
    "prepare": "HOW TO PREP",
    "cover": "WHAT TO COVER BEFORE THE INTERVIEW",
    "ask_them": "QUESTIONS TO ASK THEM",
}
PREP_SCHEMA = {
    "type": "object",
    "properties": {
        "role": _TEXT,
        "they_want": _TEXT,
        "deadline": _TEXT,
        "caution": _TEXT,
        **dict.fromkeys(SECTIONS, _LIST),
    },
    "required": ["role", "they_want", "deadline", "caution", *SECTIONS],
}


@dataclass(frozen=True)
class Services:
    """The outside world, so tests can fake it.

    search(query), read(message_id), ask(prompt, schema, data), send(email), save().
    """

    search: Callable[[str], list[dict]]
    read: Callable[[str], dict]
    ask: Callable[[str, dict, str], dict]
    send: Callable[[Email], None]
    save: Callable[[], None]


def check_replies(
    jobs: list[Job], state: State, folder: Path, now: datetime, services: Services
) -> int:
    """Email the owner about each new employer reply. Returns how many emails were sent.

    `folder` is the job-search folder. The search window moves on only once everything in it
    was handled, and handled messages are remembered, so a failure is retried next run.

    Raises whatever a service raises (MailProblem, ModelProblem).
    """
    started = int(now.timestamp())
    since = (state.mail_checked_until or started - FIRST_LOOKBACK_S) - OVERLAP_S
    query = f"-from:me -in:drafts -category:promotions -category:social after:{since}"
    fresh = [m for m in services.search(query) if m.get("id") not in state.replies]
    found = _sort(fresh, jobs, services) if fresh else []
    for reply in found[:MAX_PER_RUN]:
        services.send(_reply_email(reply, jobs, folder, now, services))
        state.replies.append(reply["id"])
        services.save()
    if len(found) <= MAX_PER_RUN:
        state.mail_checked_until = started
        services.save()
    return min(len(found), MAX_PER_RUN)


def _sort(messages: list[dict], jobs: list[Job], services: Services) -> list[dict]:
    """The employer replies among `messages`: checked ids and kinds only, oldest first."""
    applied = sorted(
        {f"{j.company}: {j.title}" for j in jobs if j.status in {"applied", "partial"}}
    )
    fields = ("id", "from", "subject", "date", "snippet")
    mail = [{name: m.get(name, "") for name in fields} for m in messages]
    data = json.dumps({"applied_to": applied, "emails": mail}, ensure_ascii=False)
    answer = services.ask("sort", SORT_SCHEMA, data)
    by_id = {m["id"]: m for m in messages}
    replies = {
        item["id"]: {**by_id[item["id"]], "kind": item["kind"], "company": item["company"]}
        for item in answer.get("replies") or []
        if item.get("id") in by_id and item.get("kind") in KINDS
    }
    return sorted(replies.values(), key=lambda m: str(m.get("date", "")))


def _reply_email(
    reply: dict, jobs: list[Job], folder: Path, now: datetime, services: Services
) -> Email:
    company = no_links(reply["company"], 80) or "Unknown company"
    head = [
        f"{KINDS[reply['kind']]} from {company}",
        f"From: {no_links(unwrap(reply.get('from')), 200)}",
        f"Subject: {no_links(unwrap(reply.get('subject')), 200)}",
        f"Received: {one_line(reply.get('date'), 40)}",
    ]
    subject = f"{KINDS[reply['kind']]}: {company}"
    if reply["kind"] == "rejection":
        return Email(subject, "\n".join([*head, "", "They're not moving forward. Nothing to do."]))
    related = _related(company, jobs)
    data = {
        "today": f"{now:%A %Y-%m-%d}",
        "email": services.read(reply["id"]),
        "applications": [
            {
                "title": j.title,
                "location": j.location,
                "url": j.url,
                "record": _read(folder, j.record),
            }
            for j in related
        ],
        "owner_profile": _read(folder, "profile.md"),
    }
    prep = services.ask("prep", PREP_SCHEMA, json.dumps(data, ensure_ascii=False))
    body = "\n".join([*head, *_prep_lines(prep), *_job_links(related)])
    _keep(folder / "replies" / f"{now:%Y-%m-%d}-{reply['id']}.md", body)
    return Email(subject, body)


def _prep_lines(prep: dict) -> list[str]:
    lines = [f"Role: {no_links(prep.get('role'), 160) or 'not stated'}", ""]
    lines += ["WHAT THEY WANT", no_links(prep.get("they_want"), 1200)]
    lines += [f"Deadline: {no_links(prep.get('deadline'), 200) or 'none given'}"]
    caution = no_links(prep.get("caution"), 400)
    if caution and caution.lower() != "none":
        lines += ["", f"CHECK FIRST: {caution}"]
    for key, heading in SECTIONS.items():
        items = [no_links(item, 500) for item in prep.get(key) or []][:15]
        if items:
            lines += ["", heading, *(f"- {item}" for item in items)]
    return lines


def _job_links(related: list[Job]) -> list[str]:
    links = [f"- {j.title}: {j.url}" for j in related if j.url]
    note = "Reply from the original email. These notes were written by Claude, so check key facts."
    return [*(["", "YOUR APPLICATION", *links] if links else []), "", note]


def _related(company: str, jobs: list[Job]) -> list[Job]:
    """Up to 3 newest applications at `company`, comparing names loosely."""
    wanted = _name(company)
    if not wanted:
        return []
    same = [j for j in jobs if j.status in {"applied", "partial"} and _name(j.company) == wanted]
    return same[-3:]


def _name(company: str) -> str:
    words = "".join(c if c.isalnum() else " " for c in company.lower()).split()
    return "".join(w for w in words if w not in {"inc", "llc", "ltd", "corp", "corporation", "co"})


def _read(folder: Path, relative: str) -> str:
    try:
        return (folder / relative).read_text(encoding="utf-8-sig")[:MAX_CONTEXT_CHARS]
    except OSError:
        return ""  # no record (or relative is ''): the prep is just less specific


def _keep(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n", encoding="utf-8", newline="\n")
