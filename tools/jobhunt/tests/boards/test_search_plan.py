"""The board scan's plan: the sample values match the old filters; other lives; nothing set."""

import itertools
import json
import random
import re
import tomllib
from pathlib import Path

import pytest

from jobhunt_tool.boards import filters
from jobhunt_tool.boards.search_plan import fill_plan, make_plan
from jobhunt_tool.cli.main import main
from jobhunt_tool.settings import parse_settings

TESTS = Path(__file__).parents[1]
YEAR = 2027

# The old filters.py, kept as the reference.
OLD_TECHNICAL = (
    r"engineer|developer|scien|data|machine learning|\bai\b|\bml\b|software|quant"
    r"|deploy|solutions|research"
)
OLD_EXCLUDED = (
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|head of|intern(ship)?s?|summer"
    r"|co-?op|fellow(ship)?|phds?|vp|vice president|architect|sales|strategist|banker"
    r"|investor|instructor|ii|iii|iv)\b"
)
OLD_YEARS = r"\b([2-9]|[1-9]\d)"
OLD_EXPERIENCED = re.compile(
    rf"{OLD_YEARS}\+\s*years"
    rf"|{OLD_YEARS}\s*(or more\s+)?years?(\s+of)?(\s+\w+){{0,3}}\s+experience"
    r"|not (a |an )?(new.grad|entry.level)",
    re.IGNORECASE,
)
OLD_FROM_ZERO = re.compile(r"\b0\s*[-\u2013]\s*\Z")


def old_match_reason(job: dict, grad_year: int) -> str | None:
    title, text = job["title"], job["text"]
    if re.search(OLD_EXCLUDED, title, re.I) or not re.search(OLD_TECHNICAL, title, re.I):
        return None
    found = OLD_EXPERIENCED.search(text)
    while found:
        if not (found[0][0].isdigit() and OLD_FROM_ZERO.search(text, 0, found.start())):
            return None
        found = OLD_EXPERIENCED.search(text, found.start() + 1)
    new_grad_title = (
        rf"new ?grad|university grad|graduate|early.career|{grad_year}|entry|junior|campus"
        r"|college|engineer,? (i|1)\b|emerging talent|residency|apprentice"
    )
    if re.search(new_grad_title, title, re.I):
        return "title"
    new_grad_text = (
        rf"new grad(uate)?s?\b|recent grad|entry.level|early.career|class of {grad_year}"
        r"|(?<!\d)0\s*[-\u2013]\s*2 years"
    )
    found = re.search(new_grad_text, text, re.I)
    return f"desc: {found[0]}" if found else None


FIRST = ["", "Senior ", "Sr. ", "Lead ", "Summer ", "New Grad ", "Junior ", "2027 ", "AI ", "ML "]
ROLE = [
    "Software Engineer",
    "Data Scientist",
    "Solutions Architect",
    "Sales Engineer",
    "Research Fellow",
    "Developer",
    "Email Coordinator",
    "Quant Instructor",
    "Deployment Manager",
    "Product Designer",
    "Aide",
    "HTML Developer",
    "Machine Learning Strategist",
]
LAST = ["", " I", " II", " 1", ", New Grad", " Intern", " (Early Career)", " 2027", " PhD"]
TEXT = [
    "",
    "Great for new grads.",
    "Recent graduates welcome.",
    "Class of 2027",
    "Entry-level role.",
    "0-2 years",
    "0 \u2013 2 years of experience",
    "3+ years of Go",
    "1-3+ years",
    "10+ years",
    "0-10+ years",
    "0-2.5 years experience",
    "0-5 years of experience",
    "2 or more years of relevant work experience",
    "not a new grad role",
    "0-2 years plus 3 years experience",
    "5 0-2 years",
    "Build things.",
]


def plan_for(level: str, roles: list) -> dict:
    data = {"run": {"level": level, "roles": roles}}
    return fill_plan(make_plan(parse_settings(data)), YEAR)


def test_the_sample_plan_matches_the_old_filters():
    sample = parse_settings(tomllib.loads((TESTS / "sample-config.toml").read_text("utf-8")))
    saved = json.loads((TESTS / "sample-plan.json").read_text("utf-8"))
    assert make_plan(sample) == saved  # the file the Pester tests scan with
    plan = fill_plan(saved, YEAR)
    assert plan["searches"] == [
        "new grad software engineer",
        "software engineer 2027",
        "early career",
    ]
    pick = random.Random(7)
    every = list(itertools.product(FIRST, ROLE, LAST))
    jobs = [{"title": "".join(parts), "text": pick.choice(TEXT)} for parts in every[::2]]
    jobs += [
        {"title": "Software Engineer", "text": " ".join(pair)}
        for pair in itertools.permutations(TEXT, 2)
    ]
    wrong = [j for j in jobs if filters.match_reason(j, plan) != old_match_reason(j, YEAR)]
    assert wrong == []


# level, roles, {title: text} kept, {title: text} dropped
LIVES = [
    (
        "any",
        ["registered nurse"],
        {"Registered Nurse - ICU": "", "Senior Registered Nurse": "10+ years"},
        {"Nursing Assistant": "", "Software Engineer": ""},
    ),
    (
        "new_grad",
        ["staff nurse"],
        {"Graduate Staff Nurse": "", "Staff Nurse": "Ideal for new graduates."},
        {"Senior Staff Nurse Graduate": "", "Graduate Staff Nurse, Ward 3": "3+ years"},
    ),
    (
        "senior",
        ["senior accountant"],
        {"Senior Accountant": "", "Accountant": "5+ years in audit", "Accountant II": "6-8 years"},
        {"Accountant": "3-5 years", "Senior Accountant Intern": "", "Senior Auditor": ""},
    ),
    (
        "internship",
        ["marketing intern"],
        {"Marketing Intern": "", "Marketing Assistant": "A summer internship."},
        {"Marketing Manager": "5 years", "Senior Marketing Intern": "", "Sales Intern": ""},
    ),
    (
        "mid",
        ["sales manager"],
        {"Sales Manager": "3+ years"},
        {"Senior Sales Manager": "", "Graduate Sales Manager": "", "Sales Manager Intern": ""},
    ),
    (
        "mid",
        ["clerk"],
        {"Data Entry Clerk": "", "College Clerk": "", "Campus Clerk 2027": ""},
        {"Junior Clerk": "", "Entry-Level Clerk": "", "Newly Qualified Clerk": ""},
    ),
    (
        "new_grad",
        ["midwife"],
        {"Newly Qualified Midwife": "", "Midwife": "Open to newly qualified staff."},
        {"Midwife": ""},
    ),
    (
        "senior",
        ["auditor"],
        {"Auditor": "5 years' experience", "Auditor II": "6 years\u2019 experience"},
        {"Auditor": "2 years' experience"},
    ),
    ("any", ["\u770b\u8b77\u5e2b"], {"\u75c5\u68df\u770b\u8b77\u5e2b": ""}, {"\u533b\u5e2b": ""}),
]


@pytest.mark.parametrize(
    ("level", "roles", "kept", "dropped"), LIVES, ids=[f"{c[0]}-{c[1][0]}" for c in LIVES]
)
def test_other_lives(level, roles, kept, dropped):
    plan = plan_for(level, roles)

    def matches(title: str, text: str) -> bool:
        return filters.match_reason({"title": title, "text": text}, plan) is not None

    assert [t for t, x in kept.items() if not matches(t, x)] == []
    assert [t for t, x in dropped.items() if matches(t, x)] == []


def test_default_searches_add_the_level_word_once():
    searches = plan_for("new_grad", ["a", "b", "c", "d"])["searches"]
    assert searches == ["graduate a", "graduate b", "graduate c"]
    said = ["new grad a", "Graduate b", "newly qualified c"]
    assert plan_for("new_grad", said)["searches"] == said
    interns = plan_for("internship", ["marketing intern", "design"])["searches"]
    assert interns == ["marketing intern", "design intern"]


@pytest.mark.parametrize("toml", ["", '[run]\nroles = ["nurse"]\n', '[run]\nlevel = "any"\n'])
def test_search_plan_refuses_until_level_and_roles_are_set(tmp_paths, capsys, toml):
    (tmp_paths / "config.toml").write_text(toml, encoding="utf-8")
    assert main(["search-plan"]) == 1
    assert "Not set up yet" in capsys.readouterr().err
