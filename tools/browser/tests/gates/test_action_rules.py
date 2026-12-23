"""Sensitive-action pattern matching with every category's default patterns."""

import pytest

from browser_tool.config import CATEGORY_PATTERNS
from browser_tool.gates import ActionRules, ConfirmRules
from browser_tool.gates.custom_patterns import COULDNT_CHECK

RULES = ActionRules([pattern for patterns in CATEGORY_PATTERNS.values() for pattern in patterns])


@pytest.mark.parametrize(
    "text",
    [
        "Buy now for $42",
        "Pay $10",
        "Place your order",
        "Send message",
        "Submit Assignment",
        "Turn in",
        "Mark as done",
        "Unsubmit",
        "Share",
        "Upload file",
        "Merge pull request",
        "Commit changes",
        "Close issue",
        "Request edit access",
        "Unsubscribe",
        "Close as not planned",
        "Delete account",
        "Move to trash",
    ],
)
def test_sensitive_texts_match(text):
    assert RULES.find_match([text]) is not None


# Only purchases, sends and deletes ask: app access grants and consent words don't.
@pytest.mark.parametrize(
    "text",
    [
        "Show details",
        "PayPal info",
        "Sender name",
        "Allow",
        "Authorize MyApp",
        "Continue as Sam",
    ],
)
def test_lookalike_words_do_not_match(text):
    assert RULES.find_match([text]) is None


@pytest.fixture
def timed_rules(monkeypatch):
    """Build timed ActionRules; every worker process is killed after the test."""
    made = []
    # Generous budget: these tests check results, not speed (the timeout test shrinks it).
    monkeypatch.setattr("browser_tool.gates.custom_patterns.CUSTOM_MATCH_TIMEOUT_S", 5.0)

    def build(patterns):
        rules = ActionRules(patterns, timed=True)
        made.append(rules)
        return rules

    yield build
    for rules in made:
        rules.close()


@pytest.mark.parametrize(
    ("patterns", "text"),
    [
        ([r"cafe"], "café"),
        ([r"cafe"], "the cafe"),
        (["cancel", r"\d+ items"], "3 items"),
        (["cancel"], "Show details"),
    ],
)
def test_worker_matches_like_in_process_re(timed_rules, patterns, text):
    assert timed_rules(patterns).find_match([text]) == ActionRules(patterns).find_match([text])


def test_timeout_counts_as_a_match_and_the_worker_restarts(timed_rules, monkeypatch):
    # (a+)+$ is refused by the config check but takes seconds in `re`, so it stands in for a
    # pattern that got past it.
    rules = timed_rules(["(a+)+$"])
    assert rules.find_match(["zzz"]) is None  # up and answering
    first_pid = rules._timed._worker.process.pid
    monkeypatch.setattr("browser_tool.gates.custom_patterns.CUSTOM_MATCH_TIMEOUT_S", 0.05)

    assert rules.find_match(["a" * 40 + "b"]) is COULDNT_CHECK  # timed out: asks, names nothing

    monkeypatch.setattr("browser_tool.gates.custom_patterns.CUSTOM_MATCH_TIMEOUT_S", 5.0)
    assert rules.find_match(["zzz"]) is None  # a fresh worker
    assert rules._timed._worker.process.pid != first_pid


def test_a_malformed_reply_asks_and_restarts(timed_rules):
    rules = timed_rules(["cancel"])
    assert rules.find_match(["zzz"]) is None
    worker = rules._timed._worker
    first_pid = worker.process.pid
    worker.check = lambda texts: {"index": 0}  # wrong shape: not an int or None

    assert rules.find_match(["zzz"]) is COULDNT_CHECK
    assert rules.find_match(["zzz"]) is None
    assert rules._timed._worker.process.pid != first_pid


def test_unchecked_custom_pattern_is_worded_not_named():
    rules = ConfirmRules({}, [], ["cancel"])
    rules._rules["custom"].find_match = lambda texts: COULDNT_CHECK
    try:
        check = rules.check_texts(["x"])
    finally:
        rules.close()
    assert check.must_confirm
    assert check.reason == "a custom pattern took too long to check, so asking"


def test_a_worker_that_cannot_start_does_not_break_building_rules(monkeypatch):
    def refuse(*args, **kwargs):
        raise OSError("no process")

    monkeypatch.setattr("browser_tool.gates.custom_patterns.subprocess.Popen", refuse)
    rules = ActionRules(["cancel"], timed=True)

    assert rules.find_match(["x"]) is COULDNT_CHECK
