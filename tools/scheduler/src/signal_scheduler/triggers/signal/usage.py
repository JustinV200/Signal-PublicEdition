"""The usage trigger: Claude's plan usage is near its limit (polled from `usage show`).

Shape:
  {"kind": "usage_near_limit", "window": "five_hour" | "weekly" | "either",
   "at_pct": 90, "every_minutes": 10}
  (at_pct defaults to config's [usage] limit for each window; every_minutes to 10)

It fires once when a window reaches the limit, and again only after that window resets
or drops back under it. Usage that can't be read raises PollError, so the daemon keeps the
last memory (the usage guard, by contrast, fails open). Like tool_down, it's a state
trigger: a window already over the limit fires on the first check.
"""

from signal_scheduler.checks import CheckContext, Errors, check_int, check_known_keys
from signal_scheduler.config import Settings
from signal_scheduler.guards import WINDOWS, UsageUnreadable, usage_windows
from signal_scheduler.triggers.checked import EVERY_FIELD, check_every, poll_every
from signal_scheduler.triggers.event import Fired, PollContext, Polled, PollError
from signal_scheduler.triggers.kind import TriggerKind

KIND = "usage_near_limit"
# The spec's "window" -> the usage file's window keys.
WINDOW_KEYS = {
    "five_hour": ("five_hour",),
    "weekly": ("seven_day",),
    "either": ("five_hour", "seven_day"),
}
WINDOW_WORDS = {"five_hour": "5-hour", "weekly": "weekly", "either": "5-hour or weekly"}
LABELS = dict(WINDOWS)


def _validate(spec: dict, ctx: CheckContext) -> Errors:
    errors = check_known_keys(spec, {"kind", "window", "at_pct", EVERY_FIELD})
    if spec.get("window") not in WINDOW_KEYS:
        errors["window"] = f"Pick one of: {', '.join(WINDOW_KEYS)}."
    if "at_pct" in spec:
        error = check_int(spec["at_pct"], 1, 100, what="percent")
        if error:
            errors["at_pct"] = error
    errors.update(check_every(spec, ctx))
    return errors


def _describe(spec: dict) -> str:
    level = f"{spec['at_pct']}%" if "at_pct" in spec else "its limit"
    return f"When {WINDOW_WORDS[spec['window']]} usage reaches {level}"


def _limit(spec: dict, key: str, settings: Settings) -> int:
    if "at_pct" in spec:
        return spec["at_pct"]
    return settings.usage_five_hour_pct if key == "five_hour" else settings.usage_weekly_pct


def _poll(spec: dict, ctx: PollContext) -> Polled:
    """Fire for each chosen window newly at or over its limit; memory: {"over": {key: reset}}."""
    try:
        windows = usage_windows(ctx.run_tool, ctx.now)
    except UsageUnreadable as error:
        # Not "under the limit": the daemon keeps the memory, so the next read can't
        # fire again in a window that already fired.
        raise PollError(str(error)) from error
    was_over = ctx.memory.get("over", {})
    over: dict[str, str] = {}
    fired = []
    for key in WINDOW_KEYS[spec["window"]]:
        if key not in windows:
            continue
        used, resets_at = windows[key]
        limit = _limit(spec, key, ctx.settings)
        if used < limit:
            continue
        over[key] = resets_at.isoformat()
        if was_over.get(key) != over[key]:
            words = f"{LABELS[key]} usage is {used:g}% (limit {limit}%)"
            # The poll time keeps a second crossing in one window from counting as a repeat.
            fired_key = f"usage:{key}:{ctx.now.isoformat()}"
            fired.append(Fired(key=fired_key, title=words, payload=words))
    return Polled(fired, {"over": over})


KINDS = {
    KIND: TriggerKind(
        name=KIND,
        validate=_validate,
        describe=_describe,
        checked=poll_every,
        poll=_poll,
    ),
}
