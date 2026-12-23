"""The extra fields `scheduler list --json` adds to each item, for the console's page.

Each stored item gains `trigger_words`, `checked`, `next_run`, `last_run` and `ended`, all
worked out here from the same code the daemon uses, so the page never rebuilds them.
"""

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.daemon import RunState
from signal_scheduler.guards import limits_reason
from signal_scheduler.history import read_runs
from signal_scheduler.triggers import trigger_kind
from signal_scheduler.triggers.signal import describe_named

ALL_RUNS = 1_000_000  # Reads the whole history once, whatever its length.
TIME_PASSED = "its time has passed"


def with_list_fields(items: list[dict], env: CliEnv) -> list[dict]:
    """Each item plus the page's fields. Reads the history and the run counts once."""
    newest = {
        run["item_id"]: run for run in read_runs(env.state_dir, None, ALL_RUNS) if "item_id" in run
    }  # oldest first, so the last record per item wins
    state = RunState(env.state_dir)
    stored = tuple(items)  # a chain trigger names the schedule it follows
    return [
        {
            **item,
            **_fields(
                item, newest.get(item["id"]), state.counts(item["id"], env.now).total, env, stored
            ),
        }
        for item in items
    ]


def _fields(
    item: dict, last: dict | None, total_runs: int, env: CliEnv, items: tuple[dict, ...]
) -> dict:
    """The five fields for one item; `last` is its newest history record or None."""
    trigger = item["trigger"]
    kind = trigger_kind(trigger["kind"])
    runs = kind.next_runs(trigger, env.now, 1, env.tz) if kind and kind.next_runs else []
    ended = TIME_PASSED if _is_past_once(trigger, kind, runs) else None
    ended = ended or limits_reason(item, total_runs, env.now)
    return {
        "trigger_words": _trigger_words(trigger, kind, items),
        "checked": kind.checked(trigger) if kind and kind.checked else None,
        "next_run": runs[0].isoformat() if runs and not item.get("paused") and not ended else None,
        "last_run": _last_run(last),
        "ended": ended,
    }


def _trigger_words(trigger: dict, kind: object, items: tuple[dict, ...]) -> str:
    """The trigger's words; a chain names the schedule it follows when that has a name."""
    if kind is None:
        return trigger["kind"]
    if trigger["kind"] == "item_done":
        return describe_named(trigger, items)
    return kind.describe(trigger)


def _is_past_once(trigger: dict, kind: object, runs: list) -> bool:
    return kind is not None and trigger.get("schedule") == "once" and not runs


def _last_run(record: dict | None) -> dict | None:
    if record is None:
        return None
    last = {key: record.get(key) for key in ("at", "result", "reason")}
    if "link" in record:
        last["link"] = record["link"]
    return last
