"""find_skip_reason: the guards every run passes (spec 7.18), each skip given in words.

In order, cheapest first: the item's limits (end date, run N times), its per-hour cap,
the global cap, its cooldown, its hours, sleep and away (conditions and pauses), and the
usage guard for runs that would start agent work. The first guard that fails names the
reason; the daemon logs it in history as "skipped".
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from signal_scheduler.config import Settings
from signal_scheduler.guards.facts import FactError, Facts

# Actions that start or wake an agent, so they spend plan usage.
AGENT_WORK_ACTIONS = frozenset({"prompt_main", "start_manager", "run_skill", "message_agent"})


@dataclass(frozen=True)
class RunCounts:
    """What the daemon remembers about past runs, as of now.

    Attributes:
        item_last_hour: This item's runs in the last hour.
        all_last_hour: Every item's runs in the last hour (test runs included).
        last_ran: When this item last ran, or None.
        total: This item's runs ever.
    """

    item_last_hour: int
    all_last_hour: int
    last_ran: datetime | None
    total: int


@dataclass(frozen=True)
class GuardInput:
    """One run's guard inputs: the item, its counts, the world's facts, the time, the caps."""

    item: dict
    counts: RunCounts
    facts: Facts
    now: datetime
    settings: Settings


def find_skip_reason(run: GuardInput) -> str | None:
    """Why this run must be skipped, in words, or None if every guard passes.

    A fact that can't be found (sleepmode down) skips the runs that depend on it, with
    that reason, rather than guess.
    """
    for check in CHECKS:
        try:
            reason = check(run)
        except FactError as error:
            return f"couldn't check sleep or away mode ({error})"
        if reason:
            return reason
    return None


def finished_reason(run: GuardInput) -> str | None:
    """Why the item is done for good (its end date passed, or it ran its N times), or None.

    The daemon logs this skip once, not on every later slot.
    """
    return _limits(run)


def limits_reason(item: dict, total_runs: int, now: datetime) -> str | None:
    """Why the item's own limits end it (end date passed, ran its N times), or None.

    The one copy of this rule: the guards and `scheduler list` both ask it.
    """
    limits = item.get("limits", {})
    end = limits.get("end_date")
    if end and now.date() > date.fromisoformat(end):
        return f"its end date, {end}, has passed"
    most = limits.get("max_runs")
    if most and total_runs >= most:
        return f"it has already run its {most} times"
    return None


def _limits(run: GuardInput) -> str | None:
    return limits_reason(run.item, run.counts.total, run.now)


def _item_cap(run: GuardInput) -> str | None:
    cap = run.item.get("limits", {}).get("max_runs_per_hour")
    if cap and run.counts.item_last_hour >= cap:
        return f"over its cap of {cap} runs an hour"
    return None


def _global_cap(run: GuardInput) -> str | None:
    cap = run.settings.global_runs_per_hour
    if run.counts.all_last_hour >= cap:
        return f"over the scheduler's cap of {cap} runs an hour"
    return None


def _cooldown(run: GuardInput) -> str | None:
    minutes = run.item.get("cooldown_minutes", 0)
    last = run.counts.last_ran
    if minutes and last is not None and run.now - last < timedelta(minutes=minutes):
        return f"in its {minutes}-minute cooldown"
    return None


def _hours(run: GuardInput) -> str | None:
    between = run.item.get("conditions", {}).get("between")
    if not between:
        return None
    clock = run.now.strftime("%H:%M")  # zero-padded "HH:MM" compares in time order
    start, end = between["from"], between["to"]
    # A window like 22:00 to 07:00 runs across midnight.
    inside = start <= clock < end if start < end else (clock >= start or clock < end)
    return None if inside else f"outside its hours ({start} to {end})"


def _presence(run: GuardInput) -> str | None:
    conditions = run.item.get("conditions", {})
    limits = run.item.get("limits", {})
    if conditions.get("only_when_not_sleeping") and run.facts.is_asleep():
        return "it only runs when sleep mode is off"
    if limits.get("pause_during_sleep") and run.facts.is_asleep():
        return "paused during sleep mode"
    if conditions.get("only_when_away") and not run.facts.is_away():
        return "it only runs when the owner is away"
    if limits.get("pause_during_away") and run.facts.is_away():
        return "paused during away mode"
    return None


def spends_usage(action: dict) -> bool:
    """True for an action that starts or wakes an agent: an agent-work kind, or a notify
    that also hands the event to main."""
    return action["kind"] in AGENT_WORK_ACTIONS or action.get("hand_to_main") is True


def _usage(run: GuardInput) -> str | None:
    if not spends_usage(run.item["action"]):
        return None
    near = run.facts.usage_near_limit()
    return f"paused by the usage guard: {near}" if near else None


CHECKS: tuple[Callable[[GuardInput], str | None], ...] = (
    _limits,
    _item_cap,
    _global_cap,
    _cooldown,
    _hours,
    _presence,
    _usage,
)
