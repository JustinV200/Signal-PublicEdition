"""The TOML writer changes only the rule keys' text and refuses what it can't rewrite cleanly."""

import difflib
import re
import tomllib
from dataclasses import replace

import pytest
from support.rules_setup import BASE_TOML, rules_of

from browser_tool.config import TOOL_ROOT
from browser_tool.rules import RULE_KEYS
from browser_tool.rules.writer import RulesWriteError, replace_rules

EXAMPLE = (TOOL_ROOT / "browser.example.toml").read_text(encoding="utf-8")
# A live-like file: a multi-line array with comments, a pattern holding ] and #, odd spacing.
LIVE = """\
# my config
[policy]
allow = [
    "a.com",  # first
    "b.com",
]
deny = []  # none
allow_all = true

[gates]
always_confirm = ["purchase"]
patterns = ['a]b#c']  # odd one
allow_secret_fields = true  # job accounts only
no_confirm_origins = ["https://docs.google.com"]

[duo]
voice_heads_up = true
"""
# A changed line must be one of ours: a rule key, or a line of a re-rendered array.
OURS = re.compile(rf"^\s*({'|'.join(RULE_KEYS)})\b|^\s*[\"'\]\[]")


@pytest.mark.parametrize("text", [EXAMPLE, LIVE], ids=["example", "live"])
def test_rewrite_keeps_comments_and_every_other_key(text: str) -> None:
    current = rules_of(text)
    proposal = replace(
        current,
        allow=(*current.allow, "c.com"),
        allow_all=not current.allow_all,
        patterns=(*current.patterns, r"\bcancel\b"),
        confirm_timeout_s=60,
    )

    result = replace_rules(text, proposal)

    assert rules_of(result) == proposal
    changed = [
        line[1:]
        for line in difflib.unified_diff(text.splitlines(), result.splitlines(), lineterm="", n=0)
        if line[0] in "+-" and line[:3] not in ("+++", "---")
    ]
    assert changed and all(OURS.match(line) for line in changed)
    for comment in re.findall(r"^\s*#.*$", text, re.MULTILINE):
        assert comment in result  # comments outside the changed values all stay
    secret = lambda toml: tomllib.loads(toml)["gates"].get("allow_secret_fields")  # noqa: E731
    assert secret(result) == secret(text)


@pytest.mark.parametrize("text", ["", "[policy]\nallow = []"], ids=["empty", "no-trailing-newline"])
def test_missing_keys_and_sections_are_added(text: str) -> None:
    proposal = replace(rules_of(BASE_TOML), allow=("a.com",), allow_all=True)

    result = replace_rules(text, proposal)

    assert rules_of(result) == proposal


@pytest.mark.parametrize(
    "text",
    [
        "[policy",
        '[browser]\nprofile_dir = """x"""\n',
        '[policy]\n"allow" = ["a.com"]\n',
        "[gates]\npatterns = ['''it's''']\n",
        '[gates]\npatterns = ["""a"b"""]\n',
    ],
    ids=["invalid-toml", "multi-line-string", "quoted-key", "literal-in-array", "basic-in-array"],
)
def test_refuses_what_it_cannot_rewrite(text: str) -> None:
    proposal = replace(rules_of(BASE_TOML), allow=("z.com",))
    with pytest.raises(RulesWriteError):
        replace_rules(text, proposal)
