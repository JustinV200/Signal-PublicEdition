"""Safety checks for the owner's [gates] regex patterns.

A pattern runs on every gated page text inside the browser server, so one with
exponential backtracking could freeze it. This file refuses those shapes up front
(the loader and the rules editor both call it). Stdlib only. (The browser also
matches these patterns in a separate worker with a time limit: gates/custom_patterns.py.)
"""

import re
import unicodedata
import warnings
from collections.abc import Sequence

# shortcut: private sre parser (the stdlib's only regex AST); if it moves, the import
# fails and the tests say so.
from re import _constants as sre_constants
from re import _parser as sre_parser

# The only brace form allowed: a plain numeric quantifier. Anything else in braces is
# unclear (other engines read {e<=1} as fuzzy matching), so it is refused.
BRACE_RE = re.compile(r"\{\d+(,\d*)?\}")
MAX_PATTERNS = 20
MAX_PATTERN_CHARS = 200

_REPEATS = (sre_constants.MAX_REPEAT, sre_constants.MIN_REPEAT, sre_constants.POSSESSIVE_REPEAT)
_BACKREFS = (sre_constants.GROUPREF, sre_constants.GROUPREF_EXISTS)
_BACKREF_WORDS = "refers back to a group, which can freeze the browser"
# Two repeats that can run long (.*.*x) backtrack polynomially, so only one is allowed; the
# alternatives across all groups multiply, so their product is capped too.
MAX_REPEATS = 6
MAX_UNBOUNDED_REPEATS = 1
MAX_ALTERNATION_PRODUCT = 64
_COUNT_WORDS = "has too many repeats (* + ? {n}), which can freeze the browser"
_ALTERNATION_WORDS = "has too many alternatives (a|b) combined, which can freeze the browser"
_TOO_LARGE_WORDS = "isn't a valid pattern: the repetition number is too large"
_NESTED_WORDS = "repeats a repeat (like (a+)+), which can freeze the browser"


def pattern_problem(pattern: str) -> str | None:
    """Say what is wrong with one pattern, or None when it is safe to save and run.

    Args:
        pattern: The regex text.

    Returns:
        Plain words (no pattern in them) or None. Checks length, control or invisible
        characters, that it compiles in `re` without warnings, no braces except numeric
        counts, no POSIX classes, then backreferences, conditionals, repeat and alternation limits.
    """
    if len(pattern) > MAX_PATTERN_CHARS:
        return f"is longer than {MAX_PATTERN_CHARS} characters"
    if any(_is_hidden(char) for char in pattern):
        return "has a control or invisible character"
    problem = _syntax_problem(pattern)
    if problem:
        return problem
    try:
        tree = sre_parser.parse(pattern)
    except re.error as error:
        return f"isn't a valid pattern: {error.msg}"
    except OverflowError:
        return _TOO_LARGE_WORDS
    return _tree_problem(tree) or _count_problem(tree) or _alternation_problem(tree)


def _syntax_problem(pattern: str) -> str | None:
    """Words unless `pattern` compiles without warnings and avoids unclear syntax."""
    if _has_odd_brace(pattern) or "[[:" in pattern:
        return "uses { } other than a count like {2} or {1,3}, or [[:class:]] syntax"
    try:
        with warnings.catch_warnings():
            # Nested sets and set operators (--, &&, ||, ~~) warn: their meaning may change.
            warnings.simplefilter("error")
            re.compile(pattern)
    except re.error as error:
        return f"isn't a valid pattern: {error.msg}"
    except OverflowError:
        return _TOO_LARGE_WORDS
    except Warning:
        return "uses set syntax (nested [ ] or && -- || ~~) that is unclear: simplify it"
    return None


def _has_odd_brace(pattern: str) -> bool:
    """True when an unescaped `{` doesn't start a plain numeric quantifier."""
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            index += 2
            continue
        if char == "{" and not BRACE_RE.match(pattern, index):
            return True
        index += 1
    return False


def patterns_problem(patterns: Sequence[str]) -> str | None:
    """Say what is wrong with a pattern list (too many, or the first bad one), or None."""
    if len(patterns) > MAX_PATTERNS:
        return f"has more than {MAX_PATTERNS} patterns"
    for pattern in patterns:
        problem = pattern_problem(pattern)
        if problem:
            return f"{pattern!r} {problem}"
    return None


def _is_hidden(char: str) -> bool:
    """Control (C*) and separator (Z*) characters, except a plain space."""
    return char != " " and unicodedata.category(char)[0] in "CZ"


def _tree_problem(tree: object) -> str | None:
    """Walk the parsed pattern; the first unsafe shape's words, or None."""
    for op, args in tree:  # type: ignore[attr-defined]
        if op in _BACKREFS:
            return _BACKREF_WORDS
        if op in _REPEATS and args[1] > 1 and _has_repeat_or_branch(args[2]):
            return _NESTED_WORDS
        for child in _children(op, args):
            problem = _tree_problem(child)
            if problem:
                return problem
    return None


def _children(op: object, args: object) -> list[object]:
    """The sub-patterns inside one parsed node."""
    if op in _REPEATS:
        return [args[2]]  # type: ignore[index]
    if op == sre_constants.SUBPATTERN:
        return [args[3]]  # type: ignore[index]
    if op == sre_constants.BRANCH:
        return list(args[1])  # type: ignore[index]
    if op in (sre_constants.ASSERT, sre_constants.ASSERT_NOT):
        return [args[1]]  # type: ignore[index]
    if op == sre_constants.ATOMIC_GROUP:
        return [args]
    return []


def _has_repeat_or_branch(tree: object) -> bool:
    """True when a repeat or an alternation sits anywhere inside `tree`."""
    for op, args in tree:  # type: ignore[attr-defined]
        if op in _REPEATS or op == sre_constants.BRANCH:
            return True
        if any(_has_repeat_or_branch(child) for child in _children(op, args)):
            return True
    return False


def _count_problem(tree: object) -> str | None:
    """Refuse more than MAX_REPEATS quantifiers, or more than one that can repeat (max over 1)."""
    total, many = _count_repeats(tree)
    return _COUNT_WORDS if total > MAX_REPEATS or many > MAX_UNBOUNDED_REPEATS else None


def _count_repeats(tree: object) -> tuple[int, int]:
    """(all repeats, repeats with max over 1) anywhere inside `tree`."""
    total = many = 0
    for op, args in tree:  # type: ignore[attr-defined]
        if op in _REPEATS:
            total += 1
            many += args[1] > 1
        for child in _children(op, args):
            child_total, child_many = _count_repeats(child)
            total, many = total + child_total, many + child_many
    return total, many


def _alternation_problem(tree: object) -> str | None:
    """Refuse when the alternative counts of all groups multiply past the cap."""
    return _ALTERNATION_WORDS if _alternation_product(tree) > MAX_ALTERNATION_PRODUCT else None


def _alternation_product(tree: object) -> int:
    """The product of the alternative counts of every BRANCH inside `tree`."""
    product = 1
    for op, args in tree:  # type: ignore[attr-defined]
        if op == sre_constants.BRANCH:
            product *= len(args[1])
        for child in _children(op, args):
            product *= _alternation_product(child)
    return product
