"""Pattern safety: exponential shapes, backreferences and hidden characters are refused."""

import pytest

from browser_tool.config import CATEGORY_PATTERNS, pattern_problem, patterns_problem

BUILT_IN = [p for patterns in CATEGORY_PATTERNS.values() for p in patterns]


@pytest.mark.parametrize(
    "pattern",
    [
        r"\bcancel\b",
        "a{2,3}",
        r"\{e\}",
        r"\b(confirm|complete) order\b",
        r"(your )?order",
        r"[a-z]+ now",
        *BUILT_IN,
    ],
)
def test_safe_patterns_pass(pattern: str) -> None:
    assert pattern_problem(pattern) is None


@pytest.mark.parametrize(
    "pattern",
    [
        "(a+)+",
        "(a|aa)*",
        r"(\w+\s?)*",
        r"(a)\1",
        "(?P<x>a)(?P=x)",
        "(?(1)a|b)",
        "x" * 201,
        "a\u202eb",
        "(unclosed",
        "a{99999999999}",
        "x{1}{e}",
        "a{1<=e<=2}",
        "x{2i+1d<=3}",
        r"(?!\${2i+1d<=3})",
        "a{e<=1}",
        "(?:buy){e<=1}",
        "[[:alpha:]]",
        "[a&&b]",
        "a?" * 30 + "a" * 30,
        ".*.*.*.*x",
        "a*a*a*a*a*b",
        ".*.*.*x",
        "(?:a.|.a)" * 20 + "b",
        r"[\s\S]*[\s\S]*x",
        r"\w+\w+x",
        ".*.*x",
        r".*\s.*x",
    ],
)
def test_unsafe_patterns_are_refused(pattern: str) -> None:
    assert pattern_problem(pattern)


def test_too_many_patterns() -> None:
    assert patterns_problem(["a"] * 21) == "has more than 20 patterns"
    assert patterns_problem(["ok", "(a+)+"]).startswith("'(a+)+' ")
