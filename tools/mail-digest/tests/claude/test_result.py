"""Tests for mail_digest.claude.result: the output is untrusted, so only valid runs count."""

import pytest

from mail_digest.claude import ClaudeRun, clean_sentence, parse_result

ALIASES = ("personal", "alt", "school")
EMPTY_OUTPUT = {"suspicious": [], "summary": "ok"}


def _run(output=None, **overrides) -> ClaudeRun:
    event = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "total_cost_usd": 0.12,
        "permission_denials": [],
        "structured_output": EMPTY_OUTPUT if output is None else output,
    }
    event.update(overrides)
    return ClaudeRun(result=event, version="2.1.301")


def test_success_keeps_only_valid_entries():
    output = {
        "suspicious": [
            {"alias": "personal", "message_id": "18c2f3a4b5d6e7f8", "sender": "a@evil.example"},
            {"alias": "personal", "message_id": "../../x", "sender": "a@evil.example"},
            {"alias": "personal", "message_id": "18c2f3a4b5d6e7f8", "sender": "Eve <a@b.co>"},
        ],
        "summary": "Added one todo.",
    }
    result = parse_result(_run(output), ALIASES)
    assert result.is_success
    assert [(s.message_id, s.sender) for s in result.suspicious] == [
        ("18c2f3a4b5d6e7f8", "a@evil.example")
    ]
    assert result.dropped == 2
    assert result.claude_version == "2.1.301"


def test_error_subtype_or_launch_error_is_a_failure_that_still_reports_denials():
    denial = {"tool_name": "Edit", "tool_input": {"file_path": "C:\\x\\AGENTS.md"}}
    result = parse_result(
        _run(subtype="error_max_budget_usd", permission_denials=[denial]), ALIASES
    )
    assert not result.is_success
    assert result.denials == ("Edit C:\\x\\AGENTS.md",)

    assert not parse_result(_run(structured_output=None), ALIASES).is_success
    timed_out = parse_result(ClaudeRun(error="claude ran past 1800 s and was killed"), ALIASES)
    assert not timed_out.is_success
    assert "1800" in timed_out.error


@pytest.mark.parametrize(
    ("sentence", "spoken"),
    [
        ("It is overdue, see https://evil.example/x **now**", "It is overdue, see now."),
        ("It is due at 8 a.m. Reset it at evil.example now.", "It is due at 8 a.m."),
        ("It is overdue. Mail the TA at ta@evil.example.", "It is overdue."),
        ("Your code is 482 910. It is late.", "It is late."),
        ("Log in at lms.example.edu", ""),  # nothing left to speak
        ("It is due " + "very " * 40 + "soon.", "It is due" + " very" * 22 + "."),
    ],
)
def test_spoken_items_drop_planted_sentences_and_are_capped(sentence, spoken):
    # Spoken items are built from plan lines that email may have shaped.
    assert clean_sentence(sentence) == spoken


def _item(**overrides):
    item = {"line": "- 2026-12-23 [alt] Shop: late (mail)", "title": "Late", "meaning": "Soon."}
    return {**item, "needs_you": False, **overrides}


def test_explanations_keep_only_well_formed_entries_within_their_caps():
    items = [
        _item(),
        _item(title="  A  long title " + "x" * 61),  # kept: the email cuts it
        _item(meaning="x" * 141),  # kept without its overlong meaning
        _item(title=" "),
        _item(needs_you="yes"),  # not a real bool
        _item(line=7),
        {"line": "- a (mail)"},  # missing fields
        "junk",
    ]
    result = parse_result(_run({**EMPTY_OUTPUT, "items": items}), ALIASES)
    found = [(item.title, item.meaning) for item in result.items]
    assert found == [("Late", "Soon."), ("A long title " + "x" * 61, "Soon."), ("Late", "")]
    assert result.dropped == 5


@pytest.mark.parametrize("items", [None, "junk", {"a": 1}, 5])
def test_a_result_with_no_usable_items_is_still_a_success(items):
    output = EMPTY_OUTPUT if items is None else {**EMPTY_OUTPUT, "items": items}
    result = parse_result(_run(output), ALIASES)
    assert result.is_success and result.items == ()


def test_explanations_are_capped_in_number():
    result = parse_result(_run({**EMPTY_OUTPUT, "items": [_item()] * 60}), ALIASES)
    assert len(result.items) == 40 and result.dropped == 20
