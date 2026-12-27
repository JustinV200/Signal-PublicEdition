"""Builds the emails that come straight from applications.csv. Pure code, no model.

- standouts: preferred, well-paid jobs the run couldn't complete, as soon as they appear;
- rundown: every N days, what was applied to and what's waiting on the owner;
- weekly total: from Sunday evening, the week's applications (Monday to Sunday).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from job_notices.tracker import Job

SUNDAY = 6
WEEK_ENDS_HOUR = 20
MAX_LISTED = 40
# Plain words for the statuses the owner can act on.
WHY = {
    "needs-info": "a question your profile doesn't answer",
    "awaiting-approval": "waiting for your OK",
    "partial": "started but not finished",
    "skipped-captcha": "a CAPTCHA only you can do",
    "skipped-needs-account": "needs an account",
    "skipped-site-rules": "the site doesn't allow automated applications",
    "failed": "the submit failed",
}


@dataclass(frozen=True)
class Email:
    """A plain-text email to the owner."""

    subject: str
    body: str


def find_standouts(jobs: list[Job], high_pay: int, sent: list[str]) -> list[Job]:
    """Open preferred jobs paying at least high_pay that weren't emailed yet, best paid first."""
    done = set(sent)
    found = [j for j in jobs if j.is_open and j.preferred and j.top_pay >= high_pay]
    return sorted((j for j in found if j.key not in done), key=lambda j: -j.top_pay)


def standout_email(jobs: list[Job]) -> Email:
    """One email for this run's standouts."""
    first = f"{jobs[0].company}, {jobs[0].title}"
    more = f" and {len(jobs) - 1} more" if len(jobs) > 1 else ""
    intro = "Signal couldn't complete these. They match what you want most and pay well, so"
    lines = [f"{intro} they're worth finishing yourself.", ""]
    for job in jobs:
        lines += [*_open_lines(job), ""]
    return Email(f"Apply yourself: {first}{more}"[:180], "\n".join(lines))


def next_rundown(through: str, every_days: int, today: date) -> tuple[date, date] | None:
    """(first day, last day) of the rundown due now, or None.

    It ends yesterday, so later runs today can't be missed. The first one covers the
    last every_days days.
    """
    if every_days <= 0:
        return None
    yesterday = today - timedelta(days=1)
    last = date.fromisoformat(through) if through else yesterday - timedelta(days=every_days)
    if (yesterday - last).days < every_days:
        return None
    return last + timedelta(days=1), yesterday


def rundown_email(jobs: list[Job], start: date, end: date) -> Email:
    """What was applied to from start to end, and what's waiting on the owner."""
    period = [j for j in jobs if j.day and start <= j.day <= end]
    applied = [j for j in period if j.status == "applied"]
    waiting = sorted((j for j in period if j.is_open), key=lambda j: (not j.preferred, -j.top_pay))
    lines = [f"{_days(start, end)}: {_count(len(applied), 'application')} sent.", ""]
    if applied:
        lines += ["APPLIED", *_capped([_applied_line(j) for j in applied]), ""]
    if waiting:
        lines.append(f"NOT COMPLETED, WAITING ON YOU ({len(waiting)}, your preferred kinds first)")
        blocks = ["\n".join(_open_lines(j)) for j in waiting]
        lines += [*_capped(blocks), ""]
    total = sum(j.status == "applied" for j in jobs)
    lines.append(f"Total so far: {_count(total, 'application')}.")
    subject = f"Job rundown: {_count(len(applied), 'application')}, {_days(start, end)}"
    return Email(subject, "\n".join(lines))


def last_ended_week(now: datetime) -> date:
    """The Sunday of the newest finished week; a week is finished from Sunday 20:00."""
    today = now.date()
    if today.weekday() == SUNDAY and now.hour >= WEEK_ENDS_HOUR:
        return today
    return today - timedelta(days=today.weekday() + 1)


def weekly_email(jobs: list[Job], sunday: date) -> Email:
    """The number of applications from Monday to `sunday`, by preferred kind, and in all."""
    monday = sunday - timedelta(days=6)
    applied = [j for j in jobs if j.status == "applied" and j.day]
    week = [j for j in applied if monday <= j.day <= sunday]
    lines = [f"Week of {_days(monday, sunday)}: {_count(len(week), 'application')} sent.", ""]
    kinds = Counter(j.preferred for j in week if j.preferred)
    lines += [f"- {kind}: {count}" for kind, count in kinds.most_common()]
    if kinds:
        lines.append(f"- Other: {len(week) - sum(kinds.values())}")
        lines.append("")
    lines.append(f"Total so far: {_count(len(applied), 'application')}.")
    subject = f"Weekly job total: {_count(len(week), 'application')}, {_days(monday, sunday)}"
    return Email(subject, "\n".join(lines))


def _applied_line(job: Job) -> str:
    tags = ", ".join(part for part in (job.preferred, _pay(job)) if part)
    return f"- {job.company}: {job.title} ({job.location or 'no location'})" + (
        f" [{tags}]" if tags else ""
    )


def _open_lines(job: Job) -> list[str]:
    kind = f" [{job.preferred}]" if job.preferred else ""
    why = WHY.get(job.status, job.status)
    return [
        f"- {job.company}: {job.title}{kind}",
        f"  {_pay(job) or 'pay not recorded'}; {job.location or 'no location'}",
        f"  Why not done: {why}. {job.reason}".rstrip(),
        f"  {job.url or '(no link)'}",
    ]


def _pay(job: Job) -> str:
    return f"up to ${job.top_pay:,}" if job.top_pay else ""


def _capped(items: list[str]) -> list[str]:
    extra = len(items) - MAX_LISTED
    return [*items[:MAX_LISTED], f"- and {extra} more in applications.csv"] if extra > 0 else items


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _days(start: date, end: date) -> str:
    return f"{start:%b} {start.day} to {end:%b} {end.day}"
