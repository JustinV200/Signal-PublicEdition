"""Tests for zerg preflight: the usage gate and the model ceiling."""

import pytest
from preflight import build_preflight, usage_view
from unit_graph import check_graph


def _usage(verdict="go", weekly=40.0, reason=""):
    """A `usage check --json` shaped dict, run through usage_view."""
    return usage_view(
        {
            "verdict": verdict,
            "reason": reason,
            "windows": {
                "seven_day": {"used_pct": weekly},
                "five_hour": {"used_pct": 30.0},
                "fable_week": None,
            },
        }
    )


def _check(make_unit, make_graph, *units):
    return check_graph(make_graph(*units, make_unit("integ", kind="integration")))


@pytest.mark.parametrize(
    ("usage", "auto", "large", "decision", "warned"),
    [
        (_usage("pause", 95.0, "Weekly usage is 95%."), True, False, "refuse", True),
        (_usage(weekly=80.0), True, False, "go", True),
        (_usage(weekly=40.0), True, False, "go", False),
        (_usage(weekly=40.0), False, False, "confirm", False),
        (None, True, False, "confirm", False),
        (_usage(weekly=40.0), True, True, "confirm", False),
    ],
)
def test_usage_gate(make_unit, make_graph, usage, auto, large, decision, warned):
    units = [make_unit(f"u{i}", size="l") for i in range(20 if large else 1)]
    result = build_preflight(_check(make_unit, make_graph, *units), usage, None, auto)
    assert result["decision"] == decision
    assert bool(result["warnings"]) == warned
    if decision == "refuse":
        assert "Weekly usage is 95%." in result["reasons"]


@pytest.mark.parametrize(
    ("ceiling", "models", "escalations", "warned"),
    [
        (None, ["sonnet", "haiku"], ["opus", "sonnet"], False),
        ("sonnet", ["sonnet", "haiku"], [None, "sonnet"], False),
        ("haiku", ["haiku", "haiku"], [None, None], True),
    ],
)
def test_models_respect_the_ceiling(make_unit, make_graph, ceiling, models, escalations, warned):
    check = _check(make_unit, make_graph, make_unit("u1"), make_unit("u2", model="haiku"))
    rows = {r["id"]: r for r in build_preflight(check, None, ceiling, True)["units"]}
    assert [rows["u1"]["model"], rows["u2"]["model"]] == models
    assert [rows["u1"]["escalate_to"], rows["u2"]["escalate_to"]] == escalations
    assert bool(build_preflight(check, None, ceiling, True)["warnings"]) == warned
