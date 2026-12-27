"""`job-notices`: one pass over everything there is to email the owner about.

The job run's run.ps1 calls it before and after each run. `--dry-run` prints the
tracker emails that are due without sending, saving or reading mail.
"""

import argparse
import functools
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta

from job_notices import mail, model, paths, reports
from job_notices.replies import Services, check_replies
from job_notices.settings import Settings, load_settings
from job_notices.state import State, load_state, save_state
from job_notices.text import one_line
from job_notices.tracker import Job, read_jobs

STATE_FILE = "sent.json"
BODY_FILE = "last-email.txt"
Send = Callable[[reports.Email], None]


def main(argv: list[str] | None = None) -> int:
    """Run once. Returns 0, or 1 when any part failed (each failure is printed and briefed)."""
    parser = argparse.ArgumentParser(prog="job-notices", description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print what's due, send nothing")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    now = datetime.now()
    try:
        settings = load_settings(paths.JOB_SEARCH_DIR)
        jobs = read_jobs(paths.JOB_SEARCH_DIR / "applications.csv")
        state = load_state(paths.STATE_DIR / STATE_FILE)
    except (OSError, ValueError, TypeError) as error:
        return _failed([f"setup: {error}"], tell_brief=not args.dry_run)
    if args.dry_run:
        send_reports(jobs, settings, state, now, _print_email, lambda: None)
        return 0
    save = functools.partial(save_state, paths.STATE_DIR / STATE_FILE, state)
    send = functools.partial(mail.send_to_owner, body_file=paths.STATE_DIR / BODY_FILE)
    problems = []
    # Each part on its own: a Claude problem mustn't hold back the rundown.
    try:
        send_reports(jobs, settings, state, now, send, save)
    except (mail.MailProblem, OSError) as error:
        problems.append(f"reports: {error}")
    if settings.reply_emails:
        services = Services(
            search=functools.partial(mail.search_mail, settings.account),
            read=functools.partial(mail.read_mail, settings.account),
            ask=model.ask,
            send=send,
            save=save,
        )
        try:
            sent = check_replies(jobs, state, paths.JOB_SEARCH_DIR, now, services)
            print(f"employer replies: {sent}")
        except (mail.MailProblem, model.ModelProblem, OSError) as error:
            problems.append(f"employer replies: {error}")
    return _failed(problems) if problems else 0


def send_reports(
    jobs: list[Job],
    settings: Settings,
    state: State,
    now: datetime,
    send: Send,
    save: Callable[[], None],
) -> None:
    """Send every tracker email that's due, recording each in `state` once it's sent."""
    standouts = reports.find_standouts(jobs, settings.high_pay, state.standouts)
    if standouts:
        send(reports.standout_email(standouts))
        state.standouts += [job.key for job in standouts]
        save()
    period = reports.next_rundown(state.rundown_through, settings.rundown_days, now.date())
    if period:
        send(reports.rundown_email(jobs, *period))
        state.rundown_through = period[1].isoformat()
        save()
    week = reports.last_ended_week(now)
    if not state.week_through:
        # First use: start with the week that's going on now.
        state.week_through = week.isoformat()
        save()
    sunday = date.fromisoformat(state.week_through) + timedelta(days=7)
    while settings.weekly_total and sunday <= week:
        send(reports.weekly_email(jobs, sunday))
        state.week_through = sunday.isoformat()
        save()
        sunday += timedelta(days=7)


def _print_email(email: reports.Email) -> None:
    print(f"=== {email.subject}\n{email.body}\n")


def _failed(problems: list[str], tell_brief: bool = True) -> int:
    """Print the problems and put them in the brief, since email may be what's broken."""
    for problem in problems:
        print(f"job-notices: {problem}", file=sys.stderr)
    if not tell_brief:
        return 1
    try:
        # Imported here so a broken brief can't stop the emails.
        from signal_brief import BriefPaths, NewEntry, append_entry

        entry = NewEntry(
            kind="heads_up",
            title="Job emails aren't going out",
            key="job-notices:problem",
            detail=one_line("; ".join(problems), 500),
            priority="high",
            untrusted=True,
            source="jobhunt",
        )
        brief = BriefPaths(state_dir=paths.BRIEF_STATE_DIR)
        append_entry(brief, entry, datetime.now().astimezone())
    except Exception as error:  # the brief is a courtesy; the exit code still tells run.ps1
        print(f"job-notices: brief: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
