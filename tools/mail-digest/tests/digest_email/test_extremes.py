"""Empty and huge emails, and a seeded random check that nothing the owner needs vanishes.

The random plans and lines are built from a few odd parts (brackets, bad dates, 12-hour
times, carried marks), each todo with its own token, so the checks can count them.
"""

import html
import random
import re
from datetime import date, timedelta

import pytest

from mail_digest.claude import Explanation
from mail_digest.digest_email import Extras, build_digest_email
from mail_digest.digest_email.build import FOOTER
from mail_digest.digest_email.render import CUT_NOTE
from mail_digest.rollover import roll_over
from mail_digest.settings import MAX_EMAIL_BODY_CHARS

TODAY = date(2026, 12, 23)
WEEKS = "terms/2026-fall/weeks"
PLAN = f"{WEEKS}/2026-12-21-to-12-27/plan.md"
NEXT_PLAN = f"{WEEKS}/2026-12-28-to-01-03/plan.md"
TEMPLATE = "# Week plan (Mon <date> to Sun <date>)\n\n## Garden\n- [ ] [garden] fill from backlog\n"
PLACEHOLDER = "- [ ] [garden] fill from backlog"
TAGS = ("chem-120", "side-project", "")
NOTES = (
    "",
    " (room 14)",
    " (real date TBA)",
    " (due TBA; link in Moodle)",
    " (2026-12-29 10:00, Main St)",
    " (room (14))",
    " (mail)",
    " (site)",
)
CARRIED = (
    "",
    " (carried)",
    " (carried from 11-01)",
    " (carried from 12-20)",
    " (carried from 09-15)",
)
MARKERS = (
    "",
    "(due {d})",
    "(was due {d})",
    "(due {d} 08:30)",
    "(due {d} 25:00)",
    "(due {d} 11:59 PM)",
    "(due 2026-02-30)",
)


def _write(root, relative, text):
    (root / relative).parent.mkdir(parents=True, exist_ok=True)
    (root / relative).write_text(text, encoding="utf-8")


def _todo(rng, token, today, in_brackets=False):
    """One open todo line whose name holds token (or whose only words are bracketed)."""
    day = today + timedelta(days=rng.choice((-40, -15, -14, -9, -8, -7, -1, 0, 1, 7, 8, 30)))
    marker = rng.choice(MARKERS).format(d=day)
    tag = rng.choice(TAGS)
    name = f"(room {token})" if in_brackets else f"Task {token}"
    parts = [
        f"[{tag}]" if tag else "",
        name,
        marker,
        rng.choice(NOTES).strip(),
        rng.choice(CARRIED).strip(),
    ]
    return "- [ ] " + " ".join(part for part in parts if part)


def _plan(rng, tokens, today):
    """A plan's text: random todos (some under Overdue), a ticked one and a placeholder."""
    lines = ["# Plan", "", "## Overdue"]
    work = ["", "## Work", PLACEHOLDER, "- [x] [chem-120] A ticked one"]
    for token in tokens:
        where = lines if rng.random() < 0.2 else work
        roll = rng.random()
        day = today + timedelta(days=rng.randint(-30, 30))
        if roll < 0.1:  # the same words, only the bracketed note differs
            where += [f"- [ ] [chem-120] Shared item (about {token}{x})" for x in "ab"]
        elif roll < 0.2:  # the same words on two due days
            where += [f"- [ ] [chem-120] Task {token} (due {day + timedelta(n)})" for n in (0, 1)]
        else:
            where.append(_todo(rng, token, today, roll > 0.85))
            if roll > 0.92:  # a real date only in an indented line
                where.append(f"  - see {today + timedelta(days=rng.randint(-5, 5))}")
    return "\n".join([*lines, *work]) + "\n"


def _tokens(text):
    """The token of each todo in text, a repeated one once per line it's on."""
    return re.findall(r"\bZq\d{3}[ab]?\b", text)


def _count(pattern, body):
    found = re.search(pattern, body)
    return int(found[1]) if found else 0


def _items(*lines):
    """Write these lines as this week's plan under a placeholder-free template; return the body."""
    return "\n".join(["# P", *lines]) + "\n"


def test_the_same_words_with_different_brackets_are_both_shown(tmp_path):
    due = "(due 2026-12-24)"
    todo = "- [ ] [a-1] "
    plan = _items(f"{todo}Email prof (about grade) {due}", f"{todo}Email prof (about lab) {due}")
    _write(tmp_path, PLAN, plan + f"{todo}Quiz {due}")
    new = {
        PLAN: [
            f"{todo}Quiz (moved to room 14) {due}",
            f"{todo}Quiz {due}",
            "1. [a-1] Quiz (mail)",
            "2. [a-1] Quiz (moved to room 14) (mail)",
            "3. [a-1] Email prof (mail)",  # a printed one already says this
            f"- [x] [a-1] Quiz {due}",  # said even with an open copy
        ]
    }
    body = build_digest_email(tmp_path, TODAY, new).body
    assert "\nEmail prof (about grade)\n" in body and "\nEmail prof (about lab)\n" in body
    # Only the new words that a printed todo doesn't already say are repeated in GOOD TO KNOW.
    assert [line for line in body.splitlines() if line.startswith("- ")] == [
        "- New to-do, due Thu Dec 24: A 1, Quiz (moved to room 14)",
        "- Plan: A 1, Quiz (moved to room 14)",
        "- Done: A 1, Quiz",
    ]


def test_twelve_new_undated_todos_overflow_into_new_mail(tmp_path):
    todos = [f"- [ ] [a-1] Chore {n:02d}" for n in range(12)]
    _write(tmp_path, PLAN, _items(*todos))
    body = build_digest_email(tmp_path, TODAY, {PLAN: todos}).body
    assert "and 2 more" in body
    assert [line for line in body.splitlines() if line.startswith("- New to-do")] == [
        "- New to-do: A 1, Chore 10",
        "- New to-do: A 1, Chore 11",
    ]


@pytest.mark.parametrize(
    ("below", "is_hidden"),
    [
        ("  - see 2026-12-30", False),
        ("  - [ ] sub (due 2026-12-30)", False),
        ("\n  - see 2026-12-30", True),
        ("## Next\n  - see 2026-12-30", True),
        ("see 2026-12-30", True),
        ("- [x] [a-1] Other\n  - see 2026-12-30", True),
        ("- [ ] [a-1] Other\n  - see 2026-12-30", True),
    ],
)
def test_only_a_todos_own_indented_lines_keep_it(tmp_path, below, is_hidden):
    _write(tmp_path, PLAN, f"# P\n\n- [ ] [a-1] Old one (carried from 11-01)\n{below}\n")
    body = build_digest_email(tmp_path, TODAY, {}).body
    assert ("A 1, Old one" not in body) == is_hidden
    assert ("1 older to-do is hidden" in body) == is_hidden


def test_dates_and_placeholders(tmp_path):
    _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    old = "(carried from 11-01)"
    _write(
        tmp_path,
        PLAN,
        _items(
            "- [ ] [a-1] Spread (due 2026-12-01) (due 2026-12-25) (due 2026-12-28)",
            f"- [ ] [a-1] Kept {old}\n  - see 2026-12-30",
            "- [ ] [garden] fill from backlog (due 2026-12-24)",
            "- [ ] [garden] fill from backlog",
        ),
    )
    body = build_digest_email(tmp_path, TODAY, {}).body
    assert "\nSpread\nDue Fri, Dec 25\nFor A 1\n" in body  # the earliest date that isn't past
    assert "- A 1, Kept" in body and "hidden" not in body  # an indented live date keeps it
    assert "\nfill from backlog\nDue tomorrow\nFor Garden\n" in body and body.count("backlog") == 1


def test_a_body_over_the_cap_is_cut_but_keeps_its_footer(tmp_path):
    lines = [f"- 2026-12-23 [alt] Sender {n}: " + "x" * 280 + " (mail)" for n in range(400)]
    body = build_digest_email(tmp_path, TODAY, {"inbox.md": lines}).body
    assert len(body) <= MAX_EMAIL_BODY_CHARS and CUT_NOTE in body
    assert body.endswith(f"{CUT_NOTE}\n\n{FOOTER}\n")
    assert body.startswith("SIGNAL DIGEST\nWednesday, December 23\n\nNothing is due")


@pytest.mark.parametrize("seed", range(40))
def test_every_open_todo_is_shown_or_counted_exactly_once(tmp_path, seed):
    rng = random.Random(seed)
    tokens = [f"Zq{n:03d}" for n in range(rng.randint(3, 30))]
    split = rng.randint(0, len(tokens))
    _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    this, following = _plan(rng, tokens[:split], TODAY), _plan(rng, tokens[split:], TODAY)
    _write(tmp_path, PLAN, this)
    _write(tmp_path, NEXT_PLAN, following)

    body = build_digest_email(tmp_path, TODAY, {}).body

    wanted = _tokens(this + following)
    shown = _tokens(body)
    counted = (
        _count(r"(\d+) more due later", body)
        + _count(r"\nand (\d+) more", body)
        + _count(r"(\d+) older to-dos? (?:is|are) hidden", body)
    )
    assert len(shown) + counted == len(wanted)
    assert "fill from backlog" not in body and body.endswith(f"{FOOTER}\n")


@pytest.mark.parametrize("seed", range(40))
def test_every_new_line_says_its_own_words(tmp_path, seed):
    rng = random.Random(seed)
    tokens = [f"Zq{n:03d}" for n in range(rng.randint(2, 20))]
    _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    plan = _plan(rng, tokens[: len(tokens) // 2], TODAY)
    _write(tmp_path, PLAN, plan)
    in_plan = [
        line for line in plan.splitlines() if line.startswith("- [ ]") and "backlog" not in line
    ]
    fresh = [_todo(rng, token, TODAY, rng.random() < 0.1) for token in tokens[len(tokens) // 2 :]]
    new_plan = [*rng.sample(in_plan, len(in_plan) // 2), *fresh]
    new_plan += [f"{n}. [chem-120] Pick Pq{n:03d} (mail)" for n in range(rng.randint(0, 3))]
    new_plan += ["  - indented Nq001 note", "Note Nq002 plain", "## heading Hq003"]
    forms = (
        "- 2026-12-23 [alt] Sender Iq{n}: news",
        "- [ ] [alt] Iq{n} news (mail)",
        "Iq{n} no bullet [alt]",
        "- Iq{n} bare (site)",
    )
    inbox = [rng.choice(forms).format(n=n) for n in range(rng.randint(0, 5))]
    new = {PLAN: new_plan, "inbox.md": inbox, "areas/x-y/README.md": ["- one"]}

    body = build_digest_email(tmp_path, TODAY, new).body

    expected = [f"Pq{n:03d}" for n in range(3) if f"Pq{n:03d}" in "".join(new_plan)]
    expected += [f"Iq{n}" for n in range(len(inbox))] + ["Nq001", "Nq002"]
    expected += _tokens("\n".join(new_plan))
    missing = [word for word in expected if word not in body]
    assert not missing and "Hq003" not in body and "Updated: X Y notes (1 line)" in body


@pytest.mark.parametrize("seed", range(40))
def test_every_open_todo_is_carried_or_named_as_left_behind(tmp_path, seed):
    rng = random.Random(seed)
    source_day = date(2026, 11, 2)
    tokens = [f"Zq{n:03d}" for n in range(rng.randint(3, 30))]
    old = _plan(rng, tokens, source_day + timedelta(days=rng.randint(0, 6)))
    old_dir = f"{WEEKS}/2026-11-02-to-11-08"
    _write(tmp_path, "templates/week-plan.md", TEMPLATE)
    _write(tmp_path, "terms/2026-fall/README.md", "# Fall\n")
    _write(tmp_path, f"{old_dir}/plan.md", old)
    day = source_day + timedelta(days=7 * rng.randint(1, 5))

    result = roll_over(tmp_path, day, dry_run=True)

    writes = dict(result.writes)
    new_plan = next(text for path, text in writes.items() if path.endswith("plan.md"))
    review = next(
        text for path, text in writes.items() if path.endswith("review.md") and old_dir in path
    )
    slipped = review.split("## Slipped")[1].split("##")[0]
    assert len(_tokens(new_plan)) + len(_tokens(slipped)) == len(_tokens(old))
    assert result.carried + result.left_behind == len(_tokens(old))


DATE_FORMS = ("2026-12-28", "12-28", "Dec 28", "2026-12-23", "23 December")
AMOUNTS = ("1,250", "$99", "3.50", "40")
EXTRAS = ("", " see shop.example", " write help@shop.example", " (room 14)")


@pytest.mark.parametrize("seed", range(60))
def test_every_new_inbox_lines_own_words_show_exactly_once_in_both_versions(tmp_path, seed):
    """Whatever the model says, the line's words are in the text and the HTML, once."""
    rng = random.Random(seed)
    lines, words, items = [], [], []
    for n in range(rng.randint(1, 8)):
        rest = f"pay {rng.choice(AMOUNTS)} by {rng.choice(DATE_FORMS)} for Thing{n}"
        rest += rng.choice(EXTRAS)
        line = f"- 2026-12-23 [alt] Sender{n}: {rest} (mail)"
        lines.append(line)
        words.append(f"{rest[:1].upper()}{rest[1:]}.")
        meaning = rng.choice(
            ("", "Nothing to do.", rest.lower(), f"{rest}, so hurry", "Call them.")
        )
        if rng.random() < 0.7:  # the rest have no explanation at all
            items.append(Explanation(line, f"Title {n}", meaning, rng.random() < 0.3))

    email = build_digest_email(tmp_path, TODAY, {"inbox.md": lines}, Extras(items=items))

    page = html.unescape(email.html).replace(chr(0x200C), "")
    for text in words:
        assert email.body.count(text) == 1 and page.count(text) == 1
