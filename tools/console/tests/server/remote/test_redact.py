"""The phone's stream swaps exception text for generic lines; the desktop keeps it."""

import pytest

from signal_console.server.remote.redact import GENERIC_ERROR, redact_event

LEAK = "OSError: C:/Users/alex/secret.txt"


def _tree(error):
    nodes = {"main": {"id": "m", "error": error}, "managers": [{"id": "a", "error": error}]}
    return {"tree": nodes}


def _switched(text):
    switch = {"to_label": "warm, local", "state": "failed", "text": text}
    return {"tree": {"main": {"id": "m", "model_switch": switch}, "managers": []}}


@pytest.mark.parametrize(
    ("name", "data", "expected"),
    [
        ("tree", _tree(LEAK), _tree(GENERIC_ERROR)),
        ("tree", _tree(None), _tree(None)),
        (  # A failed switch's reason is exception text, with or without a path in it.
            "tree",
            _switched("Couldn't switch to warm, local: KeyError: 'token'. It keeps Sonnet."),
            _switched("Couldn't switch to warm, local (the details are on the PC)."),
        ),
        (
            "note",
            {"text": f"Couldn't compact the context: {LEAK}", "priority": "normal"},
            {
                "text": "Couldn't compact the context (the details are on the PC).",
                "priority": "normal",
            },
        ),
        (
            "note",
            {"text": f"Couldn't restart main: {LEAK}"},
            {"text": "Couldn't restart main (the details are on the PC)."},
        ),
        (
            "note",
            {"text": f"KeyForge session hit an error: {LEAK}", "priority": "high"},
            {
                "text": "KeyForge session hit an error (the details are on the PC).",
                "priority": "high",
            },
        ),
        (
            "note",
            {"text": "KeyForge session finished: Tests pass. I pushed the fix."},
            {"text": "KeyForge session finished: Tests pass. I pushed the fix."},
        ),
        (
            "tasks",
            {
                "active": [],
                "done": [{"id": "a", "you": f"Failed, look at it: {LEAK}"}],
                "needsYou": 1,
            },
            {
                "active": [],
                "done": [{"id": "a", "you": "Failed, look at it (the details are on the PC)."}],
                "needsYou": 1,
            },
        ),
        ("note", {"text": "All done."}, {"text": "All done."}),
        (  # A switch of models that worked: the id is what the owner needs from it.
            "note",
            {"text": "Moved to warm, local. The old conversation is kept: 1f3a-9c."},
            {"text": "Moved to warm, local. The old conversation is kept: 1f3a-9c."},
        ),
    ],
)
def test_error_text_never_reaches_the_phone(name, data, expected):
    assert redact_event(name, data) == expected


@pytest.mark.parametrize(
    ("why", "shown"),
    [
        (
            f"Moved from qwen, local: {LEAK}.",
            "Moved from qwen, local (the details are on the PC).",
        ),
        ("You picked it.", "You picked it."),
        ("Balanced style: today's model.", "Balanced style: today's model."),
        (
            "Asked to use local models. Normal version: rooms may not use the abliterated one.",
            "Asked to use local models. Normal version: rooms may not use the abliterated one.",
        ),
    ],
)
def test_a_fallbacks_error_text_never_reaches_the_phone(why, shown):
    node = {"id": "a", "model_why": why, "moved_why": why}

    sent = redact_event("tree", {"tree": {"main": None, "managers": [node]}})

    assert sent["tree"]["managers"] == [{"id": "a", "model_why": shown, "moved_why": shown}]
