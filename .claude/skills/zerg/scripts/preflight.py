"""zerg preflight: capped models, a rough cost estimate, the usage gate and summary lines.

Works out each unit's capped model and escalation target, the estimate, the decision (refuse,
confirm or go) and the lines the manager shows. Pure; no agent cap anywhere by design.
"""

from typing import Any

from model_ceiling import clamp_model, model_tier
from unit_graph import GraphCheck

# Rough tokens one unit spends by size (its own agent turns, reading included); tune as needed.
SIZE_TOKENS = {"s": 50_000, "m": 150_000, "l": 400_000}
# Rough cost per token relative to Sonnet (price ratios); tune if prices move.
MODEL_WEIGHT = {"haiku": 0.33, "sonnet": 1.0, "opus": 1.67}
# Review and fix rounds add about half again.
REVIEW_SHARE = 0.5
# At or above this many Sonnet-equivalent tokens, --auto still asks first.
LARGE_SONNET_TOKENS = 5_000_000
# Weekly usage at or above this percent is shown as a warning.
WARN_WEEKLY_PCT = 75
# A unit that fails twice moves up one model (SKILL.md section 5).
ESCALATION = {"haiku": "sonnet", "sonnet": "opus"}


def _pct(window: object) -> float | None:
    """`used_pct` of a usage window, or None when the window is null or has no number."""
    value = window.get("used_pct") if isinstance(window, dict) else None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def usage_view(raw: object) -> dict[str, Any] | None:
    """`usage check --json` output as verdict, reason and the two percentages.

    Returns None when `raw` isn't a dict or its verdict isn't "go" or "pause".
    """
    if not isinstance(raw, dict) or raw.get("verdict") not in ("go", "pause"):
        return None
    windows = raw.get("windows")
    windows = windows if isinstance(windows, dict) else {}
    reason = raw.get("reason")
    return {
        "verdict": raw["verdict"],
        "reason": reason if isinstance(reason, str) else "",
        "weekly_pct": _pct(windows.get("seven_day")),
        "five_hour_pct": _pct(windows.get("five_hour")),
    }


def _unit_rows(check: GraphCheck, ceiling: str | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Per-unit rows (capped model, escalation target, wave) and the ceiling warnings."""
    wave_of = {uid: n for n, ids in enumerate(check.waves, 1) for uid in ids}
    rows, warnings = [], []
    for unit in check.units:
        model = clamp_model(unit["model"], ceiling).model
        target = ESCALATION.get(model)
        up = clamp_model(target, ceiling).model if target else None
        if up is not None and model_tier(up) <= model_tier(model):
            up = None
        warning = (
            f"The model ceiling is {ceiling}: units planned for {unit['model']} run on {model}."
        )
        if model != unit["model"] and warning not in warnings:
            warnings.append(warning)
        rows.append(
            {
                "id": unit["id"],
                "title": unit["title"],
                "kind": unit["kind"],
                "wave": wave_of[unit["id"]],
                "model": model,
                "escalate_to": up,
                "size": unit["size"],
                "owns": len(unit["owns"]),
            }
        )
    return rows, warnings


def _estimate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rough token totals (plain and Sonnet-equivalent, review included) and the large flag."""
    share = 1 + REVIEW_SHARE
    tokens = sum(SIZE_TOKENS[r["size"]] for r in rows) * share
    weighted = sum(SIZE_TOKENS[r["size"]] * MODEL_WEIGHT[r["model"]] for r in rows) * share
    return {
        "tokens": int(tokens),
        "sonnet_tokens": int(weighted),
        "is_large": weighted >= LARGE_SONNET_TOKENS,
    }


def _decide(
    usage: dict[str, Any] | None, estimate: dict[str, Any], auto: bool
) -> tuple[str, list[str]]:
    """(decision, reasons): refuse on a usage pause, else confirm unless auto and nothing odd."""
    if usage and usage["verdict"] == "pause":
        return "refuse", [usage["reason"] or "Usage is over the stop limit."]
    reasons = []
    if usage is None:
        reasons.append("No usage reading: check your usage before starting.")
    if estimate["is_large"]:
        millions = estimate["sonnet_tokens"] / 1_000_000
        reasons.append(f"The estimate is large: about {millions:.1f}M Sonnet-equivalent tokens.")
    return ("confirm" if not auto or reasons else "go"), reasons


def _summary(
    rows: list[dict[str, Any]],
    waves: list[list[str]],
    estimate: dict[str, Any],
    usage: dict[str, Any] | None,
    ceiling: str | None,
) -> list[str]:
    """The lines the manager shows: units, estimate, usage, ceiling."""
    models = ", ".join(
        f"{sum(r['model'] == m for r in rows)} {m}"
        for m in MODEL_WEIGHT
        if any(r["model"] == m for r in rows)
    )
    sizes = ", ".join(str(len(w)) for w in waves)
    usage_line = "Usage: no reading"
    if usage:
        shown = [
            f"{label} {'?' if v is None else f'{v:.0f}%'}"
            for label, v in (("weekly", usage["weekly_pct"]), ("5-hour", usage["five_hour_pct"]))
        ]
        usage_line = "Usage: " + ", ".join(shown)
    return [
        f"{len(rows)} units in {len(waves)} waves ({sizes}): {models}",
        f"Estimate: about {estimate['tokens'] / 1e6:.1f}M tokens "
        f"({estimate['sonnet_tokens'] / 1e6:.1f}M Sonnet-equivalent), review included",
        usage_line,
        f"Model ceiling: {ceiling or 'none'}",
    ]


def build_preflight(
    check: GraphCheck, usage: dict[str, Any] | None, ceiling: str | None, auto: bool
) -> dict[str, Any]:
    """The preflight object for a VALID graph check; `usage` is usage_view's output or None."""
    rows, warnings = _unit_rows(check, ceiling)
    estimate = _estimate(rows)
    decision, reasons = _decide(usage, estimate, auto)
    weekly = usage["weekly_pct"] if usage else None
    if weekly is not None and weekly >= WARN_WEEKLY_PCT:
        warnings.append(f"Weekly usage is {weekly:.0f}% (warning from {WARN_WEEKLY_PCT}%).")
    return {
        "ok": True,
        "decision": decision,
        "reasons": reasons,
        "warnings": warnings,
        "summary": _summary(rows, check.waves, estimate, usage, ceiling),
        "waves": check.waves,
        "units": rows,
        "estimate": estimate,
        "usage": usage,
        "ceiling": ceiling,
    }
