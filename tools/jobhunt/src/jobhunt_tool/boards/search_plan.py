"""The board scan's patterns and searches, made from config.toml.

scan-boards.ps1 (through `jobhunt search-plan`) and the Python scan both use them, so every
pattern must mean the same in .NET and in Python. The reader fills in "{grad_year}" and
ignores case.
"""

import re

from jobhunt_tool.settings import Settings, not_set_up

SENIOR_WORDS = (
    "senior",
    r"sr\.?",
    "staff",
    "principal",
    "lead",
    "head of",
    "director",
    "vp",
    "vice president",
)
INTERN_WORDS = ("intern(ship)?s?", "co-?op", "placements?", "working student")
# What a new-grad scan drops from titles.
NOT_NEW_GRAD_WORDS = (
    *SENIOR_WORDS,
    "manager",
    "intern(ship)?s?",
    "summer",
    "co-?op",
    "fellow(ship)?",
    "phds?",
    "ii",
    "iii",
    "iv",
)
# Parts of a title that say new grad.
NEW_GRAD_TITLES = (
    "new ?grad",
    "university grad",
    "graduate",
    "early.career",
    "{grad_year}",
    "entry",
    "junior",
    "campus",
    "college",
    r"engineer,? (i|1)\b",
    "emerging talent",
    "residency",
    "apprentice",
    "newly.qualified",
)
NEW_GRAD_TEXT = (
    r"new grad(uate)?s?\b|recent grad|entry.level|early.career|class of {grad_year}"
    r"|(?<!\d)0\s*[-\u2013]\s*2 years|newly.qualified"
)
# What a mid-level scan drops as whole words. Narrower than NEW_GRAD_TITLES: "college", "entry"
# or a year can be part of a mid-level title ("College Lecturer", "Data Entry Clerk").
JUNIOR_WORDS = (
    "new.?grad(uate)?s?",
    "graduates?",
    "early.career",
    "junior",
    "newly.qualified",
    "apprentice(ship)?s?",
    "entry.level",
)
# A count of 2+ years (10+, 3+, 1-3+, "3 years of experience").
_TWO_UP = r"\b([2-9]|[1-9]\d)"
EXPERIENCED_TEXT = (
    rf"{_TWO_UP}\+\s*years"
    rf"|{_TWO_UP}\s*(or more\s+)?years?(\s+of)?(\s+\w+){{0,3}}\s+experience"
    r"|not (a |an )?(new.grad|entry.level)"
)
# Cut from the text before EXPERIENCED_TEXT: "0-2 years" doesn't ask for experience.
FROM_ZERO = r"\b0\s*[-\u2013]\s*\d+"
# 5+ years. The top of a range ("3-5 years") doesn't count; a range from 5 up does.
_FIVE_UP = r"\b([5-9]|[1-9]\d)"
_NOT_RANGE_TOP = r"(?<![-\u2013])(?<![-\u2013] )"
SENIOR_TEXT = (
    rf"{_NOT_RANGE_TOP}{_FIVE_UP}\+\s*years"
    rf"|{_NOT_RANGE_TOP}{_FIVE_UP}\s*(or more\s+)?years?['\u2019]?"
    r"(\s+of)?(\s+\w+){0,3}\s+experience"
    rf"|{_FIVE_UP}\s*[-\u2013]\s*\d+\+?\s*years"
)

# Parts of a role that only say the level (and filler), so a title needn't hold them.
_LEVEL_PHRASES = (
    r"\b(new grad(uate)?s?|newly qualified|(entry|mid)[ -]level|early career|co-?op"
    r"|working student)\b"
)
_LEVEL_WORDS = {
    *("grad", "grads", "graduate", "graduates", "junior", "jr", "senior", "sr", "trainee"),
    *("intern", "interns", "internship", "internships", "placement", "of", "and", "the"),
}
# level -> (a default search, what shows the role already says it)
_LEVEL_SEARCH = {
    "new_grad": ("graduate {}", r"\b(new grad|graduate|newly qualified)"),
    "senior": ("senior {}", r"\bsenior\b"),
    "internship": ("{} intern", r"\bintern(ship)?\b"),
}
DEFAULT_SEARCH_ROLES = 3


def make_plan(settings: Settings) -> dict:
    """{include, exclude, refuse, refuse_skip, title_level, text_level, searches}.

    A pattern of "" means no rule. Raises ConfigError when the level or roles are unset.
    """
    run, scan = settings.run, settings.scan
    unset = [n for n, v in (("experience level", run.level), ("roles", run.roles)) if not v]
    if unset:
        raise not_set_up(unset)
    if scan.title_words:
        include = "|".join(map(_word, scan.title_words))
    else:
        include = _role_pattern(run.roles)
    words = "|".join(re.escape(word) for word in scan.exclude_words)
    own_words = [rf"(?<!\w)({words})(?!\w)"] if words else []
    rules = _level_rules(run.level, (*run.roles, *scan.title_words))
    rules["exclude"] = "|".join(rules.pop("excluded") + own_words)
    searches = list(scan.searches) or _default_searches(run.level, run.roles)
    return {"include": include, **rules, "searches": searches}


def fill_plan(plan: dict, grad_year: int) -> dict:
    """The plan with "{grad_year}" replaced in every pattern and search."""

    def fill(text: str) -> str:
        return text.replace("{grad_year}", str(grad_year))

    return {k: list(map(fill, v)) if isinstance(v, list) else fill(v) for k, v in plan.items()}


def _level_rules(level: str, own: tuple[str, ...]) -> dict:
    """The level's title and text rules.

    A word the user's own roles or title words hold never excludes a title.
    """

    def unused(patterns: tuple[str, ...]) -> list[str]:
        wrap = r"\b({})\b"
        kept = [p for p in patterns if not any(re.search(wrap.format(p), t, re.I) for t in own)]
        return [wrap.format("|".join(kept))] if kept else []

    rules = dict.fromkeys(("refuse", "refuse_skip", "title_level", "text_level"), "")
    rules["excluded"] = []
    if level == "new_grad":
        rules["excluded"] = unused(NOT_NEW_GRAD_WORDS)
        rules |= {"refuse": EXPERIENCED_TEXT, "refuse_skip": FROM_ZERO}
        rules |= {"title_level": "|".join(NEW_GRAD_TITLES), "text_level": NEW_GRAD_TEXT}
    elif level == "internship":
        rules["excluded"] = unused(SENIOR_WORDS)
        interns = rf"\b({'|'.join(INTERN_WORDS)})\b"
        rules |= {"title_level": interns, "text_level": interns}
    elif level == "mid":
        rules["excluded"] = unused((*SENIOR_WORDS, *INTERN_WORDS, *JUNIOR_WORDS))
    elif level == "senior":
        rules["excluded"] = unused(INTERN_WORDS)
        rules |= {"title_level": rf"\b({'|'.join(SENIOR_WORDS)})\b", "text_level": SENIOR_TEXT}
    return rules


def _word(text: str) -> str:
    """3 or fewer of a-z and 0-9 match as a whole word, anything else anywhere.

    Scripts written without spaces (Japanese, Chinese) have no word edges to match on.
    """
    escaped = re.escape(text)
    is_short = re.fullmatch("[A-Za-z0-9]{1,3}", text)
    return rf"(?<!\w){escaped}(?!\w)" if is_short else escaped


def _role_pattern(roles: tuple[str, ...]) -> str:
    """A title matches when it holds every word of one role."""
    choices = []
    for role in roles:
        every = [w.rstrip(".") for w in re.findall(r"[\w+#.']+", role) if w.rstrip(".")]
        bare = re.sub(_LEVEL_PHRASES, " ", role, flags=re.I)
        words = [w.rstrip(".") for w in re.findall(r"[\w+#.']+", bare) if w.rstrip(".")]
        words = [w for w in words if w.lower() not in _LEVEL_WORDS] or every or [role]
        choices.append("".join(f"(?=.*{_word(w)})" for w in words))
    return f"^(?:{'|'.join(choices)})"


def _default_searches(level: str, roles: tuple[str, ...]) -> list[str]:
    form, said = _LEVEL_SEARCH.get(level, ("{}", "$^"))
    chosen = roles[:DEFAULT_SEARCH_ROLES]
    return [role if re.search(said, role, re.I) else form.format(role) for role in chosen]
