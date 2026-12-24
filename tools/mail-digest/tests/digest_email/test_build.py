"""Tests for the digest email's content: built from a fake life/ and one run's edits.

Every course, person and company here is a placeholder.
"""

from datetime import date, timedelta

import pytest

from mail_digest.claude import Explanation
from mail_digest.digest_email import (
    Extras,
    NewsStory,
    RunEdits,
    build_digest_email,
    email_digest,
    run_changes,
)
from mail_digest.digest_email import step as step_module
from mail_digest.digest_email.build import FOOTER, NO_EXTRAS
from mail_digest.kb import snapshot, week_folder_name

TODAY = date(2026, 12, 23)  # a Wednesday
WEEKS = "terms/2026-fall/weeks"
PLAN = f"{WEEKS}/2026-12-21-to-12-27/plan.md"
NEXT_PLAN = f"{WEEKS}/2026-12-28-to-01-03/plan.md"
TEMPLATE = "# Week plan (Mon <date> to Sun <date>)\n\n## Garden\n- [ ] [garden] fill from backlog\n"
PLAN_TEXT = """# Week plan (Mon 2026-12-21 to Sun 2026-12-27)

Due format: (due YYYY-MM-DD HH:MM).

## Overdue
- [ ] [xyz-101] Final exam (was due 2026-12-17 09:00; carried from 12-14) (mail)
- [ ] [errands] Ancient chore (was due 2026-11-01; carried from 10-26)
- [x] [side-project] A41 Poster

## Priorities
1. [chem-120] Reading quiz first

## CHEM 120
- [ ] [chem-120] Reading quiz (due 2026-12-24 23:59; 90 min, one sitting; carried from 12-14) (mail)
- [ ] [xyz-101] Cumulative quiz (due 2026-12-23 08:00)
- [ ] [chem-120] Project demo (due 2027-01-30 17:00)

## Garden
- [ ] [garden] fill from backlog (carried from 12-14)
- [ ] [garden] Send the parts list (carried from 12-20)
- [ ] [garden] Old idea (carried from 11-20)
"""
NEXT_TEXT = """# Next week
- [ ] [chem-120] Lab 9 (due 2026-12-28 23:59)
- [ ] [xyz-101] Room booking, TODO: verify submitted (due 2026-12-30 10:30)
"""
JOBS = "- 2026-12-23 [alt] Job search: rejections from Acme Co and Widget Inc (mail)"
FORM = "- 2026-12-23 [school] Registrar: the room swap form is due Friday (mail)"
PARCEL = "- 2026-12-23 [personal] Shop Co: your parcel is late (mail)"
HEADINGS = {"NEEDS YOU", "OVERDUE", "COMING UP", "GOOD TO KNOW", "NO DATE", "TOP NEWS STORY"}


def _write(life, relative, text):
    (life / relative).parent.mkdir(parents=True, exist_ok=True)
    (life / relative).write_text(text, encoding="utf-8")


@pytest.fixture
def life(tmp_path):
    _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    _write(tmp_path, PLAN, PLAN_TEXT)
    _write(tmp_path, NEXT_PLAN, NEXT_TEXT)
    return tmp_path


def _body(life, new_lines=None, today=TODAY, extras=NO_EXTRAS):
    return build_digest_email(life, today, new_lines or {}, extras).body


def _plan_of(life, *lines, today=TODAY):
    """Replace this week's plan with these todo lines and return the email body."""
    plan = f"{WEEKS}/{week_folder_name(today)}/plan.md"
    _write(life, PLAN, "# Plan\n")
    _write(life, NEXT_PLAN, "# Next\n")
    _write(life, plan, "# Plan\n\n## Work\n" + "\n".join(lines) + "\n")
    return _body(life, today=today)


def _in(days, clock=None):
    """A due marker `(due YYYY-MM-DD[ HH:MM])` for TODAY plus days."""
    return f"(due {TODAY + timedelta(days=days)}{' ' + clock if clock else ''})"


def _section(body, title):
    """The non-blank lines under a heading of body, up to the next heading or the footer."""
    blocks = body.split("\n\n")
    if title not in blocks:
        return []
    lines = []
    for block in blocks[blocks.index(title) + 1 :]:
        if block in HEADINGS or block.startswith(("3 older", "1 older", FOOTER[:12])):
            break
        lines += block.splitlines()
    return lines


def _explained(*pairs):
    """Explanations for these (line, title, detail, needs_you) tuples."""
    return tuple(Explanation(*pair) for pair in pairs)


def test_golden_email_has_every_section(life):
    editable = (PLAN, "inbox.md", "terms/2026-fall/courses/hist-205/README.md")
    _write(life, "inbox.md", "# Inbox\n")
    before = snapshot(life, editable)
    new_todo = "- [ ] [garden] Water the plants (due 2026-12-26 12:00) (mail)"
    old_todo = "- [ ] [garden] Dusty shelf (was due 2026-11-02) (mail)"
    _write(life, PLAN, PLAN_TEXT + new_todo + "\n" + old_todo + "\n")
    _write(life, "inbox.md", f"# Inbox\n{JOBS}\n{FORM}\n{PARCEL}\n")
    _write(life, editable[2], "# HIST 205\n- Note one (mail)\n- Note two (mail)\n")
    items = _explained(
        (JOBS, "Two job rejections", "Acme Co and Widget Inc both said no. Nothing to do.", False),
        (FORM, "Room swap form due Friday", "The registrar needs it signed by Friday.", True),
    )
    news = NewsStory("Big story happens", "Some more words.", "Example News", "https://n.example/a")

    extras = Extras(("the sky fell",), items, news)
    body = _body(life, run_changes(life, before, editable), extras=extras)

    assert body.splitlines() == [
        "SIGNAL DIGEST",
        "Wednesday, December 23",
        "",
        "1 thing is overdue and 5 are due in the next 7 days. "
        "You have 3 updates from your mail. 1 of them looks like it needs you.",
        "",
        "WARNING: the sky fell",
        "",
        "NEEDS YOU",
        "",
        "Room swap form due Friday",
        "The room swap form is due Friday.",
        "The registrar needs it signed by Friday.",
        "From Registrar, to your school account",
        "",
        "OVERDUE",
        "",
        "Final exam",
        "Was due Thu, Dec 17",
        "For XYZ 101",
        "",
        "COMING UP",
        "",
        "Cumulative quiz",
        "Due today at 8:00 AM",
        "For XYZ 101",
        "",
        "Reading quiz (90 min, one sitting)",
        "Due tomorrow at 11:59 PM",
        "For CHEM 120",
        "",
        "Water the plants",
        "Due Sat, Dec 26 at 12:00 PM",
        "For Garden",
        "",
        "Lab 9",
        "Due Mon, Dec 28 at 11:59 PM",
        "For CHEM 120",
        "",
        "Room booking, check this",
        "Due Wed, Dec 30 at 10:30 AM",
        "For XYZ 101",
        "",
        "1 more due later.",
        "",
        "GOOD TO KNOW",
        "",
        "Two job rejections",
        "Rejections from Acme Co and Widget Inc.",
        "Acme Co and Widget Inc both said no. Nothing to do.",
        "From Job search, to your alt account",
        "",
        "Shop Co",  # no explanation: the line in words
        "Your parcel is late.",
        "From your personal account",
        "",
        "- New to-do, was due Mon Nov 2: Garden, Dusty shelf",
        "- Updated: HIST 205 notes (3 lines)",
        "",
        "NO DATE",
        "",
        "- Garden, Send the parts list",
        "",
        "TOP NEWS STORY",
        "",
        "Big story happens",
        "Some more words.",
        "https://n.example/a",
        "Example News",
        "",
        "3 older to-dos are hidden. They're still in this week's plan.",
        "",
        FOOTER,
    ]
    assert "fill from backlog" not in body and "(mail)" not in body


@pytest.mark.parametrize(
    ("line", "section", "shown"),
    [
        # Coming up: today (even with the time passed) to 7 days ahead; 8 is "later".
        (
            f"- [ ] [a-1] T {_in(0, '00:01')}",
            "COMING UP",
            ["T", "Due today at 12:01 AM", "For A 1"],
        ),
        (f"- [ ] [a-1] T {_in(1)}", "COMING UP", ["T", "Due tomorrow", "For A 1"]),
        (f"- [ ] [a-1] T {_in(1, '12:00')}", "COMING UP", ["T", "Due tomorrow at 12:00 PM"]),
        (f"- [ ] [a-1] T {_in(1, '18:45')}", "COMING UP", ["T", "Due tomorrow at 6:45 PM"]),
        (f"- [ ] [a-1] T {_in(7, '23:59')}", "COMING UP", ["T", "Due Wed, Dec 30 at 11:59 PM"]),
        (
            f"- [ ] [a-1] T {_in(8)}",
            "COMING UP",
            ["Nothing due in the next 7 days.", "1 more due later."],
        ),
        # The latest of several markers counts.
        (f"- [ ] [a-1] T {_in(-20)} {_in(2)}", "COMING UP", ["T", "Due Fri, Dec 25"]),
        # Overdue: 1 to 7 days ago, listed by the day it was due; 8 is hidden.
        (f"- [ ] [a-1] T {_in(-1)}", "OVERDUE", ["T", "Was due Tue, Dec 22", "For A 1"]),
        (f"- [ ] [a-1] T {_in(-7)}", "OVERDUE", ["T", "Was due Wed, Dec 16", "For A 1"]),
        (f"- [ ] [a-1] T {_in(-8)}", None, None),
        ("- [ ] [a-1] T (was due 2026-12-20 17:00)", "OVERDUE", ["T", "Was due Sun, Dec 20"]),
        # ... unless its text holds a real date today or later.
        (
            "- [ ] [a-1] T (was due 2026-12-01; now 2026-12-30)",
            "OVERDUE",
            ["T (now 2026-12-30)", "Was due Tue, Dec 1"],
        ),
        # Undated: shown until carried 14 days ago; a plain or missing mark isn't old.
        ("- [ ] [a-1] T (carried from 12-10)", "NO DATE", ["- A 1, T"]),  # 13 days
        ("- [ ] [a-1] T (carried from 12-09)", None, None),  # 14 days
        (
            "- [ ] [a-1] T (carried from 12-01; see 2026-12-30)",
            "NO DATE",
            ["- A 1, T (see 2026-12-30)"],
        ),
        ("- [ ] [a-1] T (carried)", "NO DATE", ["- A 1, T"]),
        ("- [ ] [a-1] T", "NO DATE", ["- A 1, T"]),
        ("- [ ] [a-1] T (due 2026-02-30)", "NO DATE", ["- A 1, T (due 2026-02-30)"]),  # not real
        ("- [ ] [a-1] T (due 2026-02-30; carried from 11-01)", None, None),
        (
            "- [ ] [a-1] T (due 2026-12-24 11:59 PM)",
            "NO DATE",
            ["- A 1, T (due 2026-12-24 11:59 PM)"],
        ),
    ],
)
def test_boundaries(life, line, section, shown):
    body = _plan_of(life, line)
    if section is None:
        assert "1 older to-do is hidden. It's still in this week's plan." in body
        assert "OVERDUE" not in body and "NO DATE" not in body
        assert _section(body, "COMING UP") == ["Nothing due in the next 7 days."]
    else:
        assert _section(body, section)[: len(shown)] == shown
        assert "hidden" not in body


def test_year_change_in_late_december(life):
    body = _plan_of(life, "- [ ] [a-1] T (due 2027-01-02 10:00)", today=date(2026, 12, 29))
    assert _section(body, "COMING UP")[:2] == ["T", "Due Sat, Jan 2, 2027 at 10:00 AM"]
    body = _plan_of(life, "- [ ] [a-1] T (due 2026-12-30)", today=date(2027, 1, 3))
    assert _section(body, "OVERDUE")[:2] == ["T", "Was due Wed, Dec 30, 2026"]


def test_the_order_of_each_list_and_what_counts_as_the_same_todo(life):
    _write(life, PLAN, f"# P\n- [ ] [a-1] Same {_in(5)}\n- [ ] [a-1] Same {_in(2)}\n")
    _write(
        life,
        NEXT_PLAN,
        f"# N\n- [ ] [a-1] Same {_in(5)}\n- [ ] [a-1] Old {_in(-5)}\n- [ ] [a-1] Older {_in(-6)}\n",
    )
    body = _body(life)
    # The same tag and name on two due days are two todos; on the same day, one.
    soon = _section(body, "COMING UP")
    assert [line for line in soon if line.startswith("Due")] == [
        "Due Fri, Dec 25",
        "Due Mon, Dec 28",
    ]
    assert [line for line in _section(body, "OVERDUE") if line in ("Old", "Older")] == [
        "Old",
        "Older",
    ]


def test_undated_list_stops_at_ten_and_overdue_without_a_date_goes_last(life):
    body = _plan_of(life, *[f"- [ ] [a-1] Task {n:02d}" for n in range(13)])
    undated = _section(body, "NO DATE")
    assert len(undated) == 11 and undated[-1] == "and 3 more"
    plan = f"# P\n## Overdue\n- [ ] [a-1] Lost\n- [ ] [a-1] Late {_in(-2)}\n"
    plan += "- [ ] [a-1] Long lost (carried from 11-16)\n"  # two weeks old or more: hidden
    _write(life, PLAN, plan)
    assert _section(_body(life), "OVERDUE") == [
        "Late",
        "Was due Mon, Dec 21",
        "For A 1",
        "Lost",
        "No due date",
        "For A 1",
    ]


@pytest.mark.parametrize(
    ("this", "next_", "where"),
    [
        ("- [ ] [a-1] Old (was due 2026-10-01)", "", "this week's plan"),
        ("", "- [ ] [a-1] Old (was due 2026-10-01)", "next week's plan"),
        (
            "- [ ] [a-1] Old (was due 2026-10-01)",
            "- [ ] [a-1] Older (was due 2026-10-02)",
            "your week plans",
        ),
    ],
)
def test_the_hidden_line_says_which_plan_holds_them(life, this, next_, where):
    _write(life, PLAN, f"# P\n{this}\n")
    _write(life, NEXT_PLAN, f"# N\n{next_}\n")
    assert f"still in {where}." in _body(life)


def test_placeholders_are_never_shown_or_counted(life):
    body = _plan_of(
        life,
        "- [ ] [garden] fill from backlog",
        "- [ ] [garden] fill from backlog (carried from 11-01)",
        "- [ ] [garden] Real task",
    )
    assert _section(body, "NO DATE") == ["- Garden, Real task"]
    assert "hidden" not in body and "backlog" not in body


def test_new_mail_is_in_words_and_never_repeats_what_is_shown(life):
    shown = f"- [ ] [a-1] Shown {_in(1)} (mail)"
    again = f"- [ ] [a-1] Shown {_in(3)} (mail)"  # the same name on another day is new
    hidden = "- [ ] [a-1] Hidden (was due 2026-10-01) (mail)"
    later = f"- [ ] [a-1] Later {_in(30)} (mail)"
    ticked = "- [x] [a-1] Done thing (confirmed by email 2026-12-23) (mail)"
    long_note = "- 2026-12-23 [alt] Sender: " + "detail " * 60 + "(mail)"
    inbox = [
        JOBS,
        "- [ ] 2026-12-23 [personal] Bank: ready (site)",
        "No bullet here [alt] (mail)",
        long_note,
    ]
    plan = [
        shown,
        again,
        hidden,
        later,
        ticked,
        "2. [a-1] Shown (mail)",
        "1. [a-1] a priority (mail)",
    ]
    new = {
        "inbox.md": inbox,
        PLAN: [*plan, "  - pre-lab first (2026-12-24)", "Note: bring ID", "## heading"],
        "areas/job-search/README.md": ["- one line"],
        "terms/2026-fall/courses/hist-205/README.md": ["- one", "- two", "- three"],
    }
    _write(life, PLAN, f"# P\n{shown}\n")
    lines = _section(_body(life, new), "GOOD TO KNOW")
    assert lines[:3] == [
        "Job search",
        "Rejections from Acme Co and Widget Inc.",
        "From your alt account",
    ]
    assert lines[3:6] == ["Bank", "Ready.", "From your personal account"]
    assert lines[6] == "No bullet here [alt]"  # an alias not at the start stays in the words
    assert lines[7] == "Sender" and lines[8].startswith("Detail detail") and "..." in lines[8]
    assert len(lines[8]) <= 300 and lines[9] == "From your alt account"
    assert lines[10:] == [
        "- New to-do, due Sat Dec 26: A 1, Shown",
        "- New to-do, was due Thu Oct 1: A 1, Hidden",
        "- New to-do, due Fri Jan 22 2027: A 1, Later",
        "- Done: A 1, Done thing (confirmed by email 2026-12-23)",
        "- Plan: A 1, a priority",
        "- Plan: pre-lab first (2026-12-24)",
        "- Plan: Note: bring ID",
        "- Updated: Job Search notes (1 line)",
        "- Updated: HIST 205 notes (3 lines)",
    ]


@pytest.mark.parametrize(
    ("explained", "summary", "has_needs_section"),
    [
        ((), "There are no new updates from your mail.", False),
        # The summary never says nobody needs the owner: the model could be wrong.
        ((False, False), "You have 2 updates from your mail.", False),
        ((False,), "You have 1 update from your mail.", False),
        ((True,), "You have 1 update from your mail. It looks like it needs you.", True),
        (
            (True, False),
            "You have 2 updates from your mail. 1 of them looks like it needs you.",
            True,
        ),
        (
            (True, True),
            "You have 2 updates from your mail. 2 of them look like they need you.",
            True,
        ),
        ((False, None), "You have 2 updates from your mail.", False),
        (
            (True, None),
            "You have 2 updates from your mail. 1 of them looks like it needs you.",
            True,
        ),
    ],
)
def test_the_summary_counts_updates_and_never_says_nobody_needs_you(
    life, explained, summary, has_needs_section
):
    lines = [f"- 2026-12-23 [alt] Sender {n}: news (mail)" for n in range(len(explained))]
    items = tuple(
        Explanation(line, f"Title {n}", "Words.", flag)
        for n, (line, flag) in enumerate(zip(lines, explained, strict=True))
        if flag is not None
    )
    body = _body(life, {"inbox.md": lines}, extras=Extras(items=items))
    assert summary in body
    assert "none of them" not in body and "doesn't need you" not in body
    assert ("NEEDS YOU" in body) == has_needs_section
    assert "Nothing from your mail today." not in body and "Nothing today." not in body
    # Every new inbox line appears exactly once, explained or not.
    assert sum(f"Sender {n}" in body or f"Title {n}" in body for n in range(len(lines))) == len(
        lines
    )


@pytest.mark.parametrize("plans", ["none", "empty", "nothing open"])
def test_nothing_to_say(tmp_path, plans):
    if plans == "empty":
        _write(tmp_path, PLAN, "")
    if plans == "nothing open":
        _write(tmp_path, PLAN, "# P\n- [x] [a-1] Done\n- [ ] [garden] fill from backlog\n")
        _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    email = build_digest_email(tmp_path, TODAY, {})
    assert email.subject == "Signal digest 2026-12-23"
    assert email.body.splitlines() == [
        "SIGNAL DIGEST",
        "Wednesday, December 23",
        "",
        "Nothing is due in the next 7 days. There are no new updates from your mail.",
        "",
        "COMING UP",
        "",
        "Nothing due in the next 7 days.",
        "",
        FOOTER,
    ]


NEW_TODO = "- [ ] [garden] Water the plants (due 2026-12-30) (mail)"


@pytest.mark.parametrize(
    ("new_lines", "is_planned", "is_said"),
    [
        ({}, False, True),
        ({PLAN: [NEW_TODO]}, False, False),
        ({PLAN: [NEW_TODO]}, True, False),  # already listed under Coming up
        ({"areas/x-y/README.md": ["- one", "- two"]}, False, False),
    ],
)
def test_no_new_updates_is_said_only_when_the_run_added_nothing(
    tmp_path, new_lines, is_planned, is_said
):
    if is_planned:
        _write(tmp_path, PLAN, f"# P\n{NEW_TODO}\n")
    body = _body(tmp_path, new_lines)
    assert ("no new updates" in body) == is_said
    assert body.count("Water the plants") == (PLAN in new_lines)


def test_a_late_colon_is_not_a_sender_and_a_fuller_meaning_stays(life):
    exam = "The final exam for the statistics course moved to Friday 12-25 at 8 AM in room 113"
    line = f"- 2026-12-23 [alt] {exam}: bring your ID (mail)"
    form = "- 2026-12-23 [alt] Office: form is due (mail)"
    items = _explained(
        (line, "Exam moved", "", False), (form, "Form due", "The form is due Friday 12-25.", False)
    )
    body = _body(life, {"inbox.md": [line, form]}, extras=Extras(items=items))
    assert f"{exam}: bring your ID.\nFrom your alt account" in body
    assert "Form is due.\nThe form is due Friday 12-25.\nFrom Office" in body


def test_an_explained_line_shows_its_own_words_title_meaning_and_sender(life):
    rent = "- 2026-12-23 [alt] Landlord: pay 1,250 dollars by Mon 12-28 or lose the lease (mail)"
    items = _explained((rent, "Rent is due Monday", "Pay it before Monday, or call them.", True))
    body = _body(life, {"inbox.md": [rent]}, extras=Extras(items=items))
    assert (
        "Rent is due Monday\n"
        "Pay 1,250 dollars by Mon 12-28 or lose the lease.\n"
        "Pay it before Monday, or call them.\n"
        "From Landlord, to your alt account\n"
    ) in body
    # A meaning that only repeats the line, or is empty, is left out.
    for meaning in ("pay 1,250 dollars by mon 12-28 or lose the lease", ""):
        items = _explained((rent, "Rent is due Monday", meaning, False))
        body = _body(life, {"inbox.md": [rent]}, extras=Extras(items=items))
        assert "lease.\nFrom Landlord, to your alt account" in body


def test_needs_you_appears_only_with_items_and_coming_up_keeps_its_empty_line(tmp_path):
    for due in ("2026-12-26", "2026-12-23", "2026-12-20"):
        _write(tmp_path, PLAN, f"# P\n\n## Work\n- [ ] [garden] Water (due {due}) (mail)\n")
        assert "NEEDS YOU" not in _body(tmp_path)
    _write(tmp_path, PLAN, "# P\n")
    body = _body(tmp_path)
    assert "Nothing due in the next 7 days." in body and "Nothing from" not in body


def test_a_build_that_breaks_with_the_items_is_retried_without_them(life, monkeypatch):
    real = build_digest_email

    def fussy(life_dir, today, changes, extras):
        if extras.items or extras.news:
            raise ValueError("bad explanation")
        return real(life_dir, today, changes, extras)

    monkeypatch.setattr(step_module, "build_digest_email", fussy)
    sent = []
    line = "- 2026-12-23 [alt] Shop Co: your parcel is late (mail)"
    _write(life, "inbox.md", f"# Inbox\n{line}\n")
    edits = RunEdits(
        life,
        TODAY,
        ("inbox.md",),
        {"inbox.md": b"# Inbox\n"},
        items=_explained((line, "A title", "Words.", False)),
        fetch_news=lambda: NewsStory("Big story", "More.", "Example News", ""),
    )
    assert email_digest(edits, lambda email: sent.append(email) or True)
    assert "Shop Co" in sent[0].body and "Big story" not in sent[0].body
    monkeypatch.setattr(step_module, "build_digest_email", lambda *args: 1 / 0)
    assert not email_digest(edits, lambda email: True)
