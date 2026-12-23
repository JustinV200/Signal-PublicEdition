"""What each row can do (Pause, Run now, Remove, Edit) and why not, in words. Pure.

A tool's output is untrusted, so `contract_caps` accepts only the exact shapes the schedules
contract (v2) defines and drops the rest. Setup, scheduler and wait rows are our own data.
A tool row carries `version` (stamped from the reply's top level by `read_contract`).
"""

import re
from typing import Any

MAX_WORDS_CHARS = 300
MAX_OPTIONS = 10
MAX_CHOICES = 20
MAX_CHOICE_CHARS = 80
MAX_LABEL_CHARS = 80
MAX_WHEN_VALUE_CHARS = 20
MAX_TZ_CHARS = 64
MAX_SETUP_TIMES = 6
CONTRACT_VERSION = 2
TIME_OF_DAY = re.compile(r"\d{2}:\d{2}")
DATETIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
OPTION_NAME = re.compile(r"[a-z][a-z0-9-]{0,30}")
OPTION_TYPES = ("bool", "int", "choice", "text")
WHY_KEYS = ("pause", "run", "remove", "edit")
FLAG_FOR = {"pause": "can_pause", "run": "can_run_now", "remove": "can_remove", "edit": "can_edit"}

MISSING_WORDS = "it isn't set up; Set up again adds it back"
LOGON_EDIT_WORDS = "it starts at login, so there's no time to change"
OTHER_EDIT_WORDS = "its trigger is one this page can't change; change it in Task Scheduler"
OTHER_EDIT_WORDS_LINUX = "its trigger is one this page can't change; change it in its systemd timer"
WAIT_ENDED_WORDS = "it has fired or ended; ask the agent to wait again"
WAIT_GONE_WORDS = "its schedule is gone"
EVENT_WAIT_WORDS = "you can change its words, but not its trigger: it waits for an event"


def _no_why() -> dict[str, str | None]:
    return {key: None for key in WHY_KEYS}


def scheduler_caps() -> dict[str, Any]:
    """A scheduler item: every action is available."""
    return {"can_remove": True, "can_edit": True, "why_not": _no_why()}


def wait_caps(*, is_ended: bool, is_gone: bool, is_event: bool) -> dict[str, Any]:
    """An agent wait: Cancel always; Edit while it's open (an event wait can't take a time)."""
    why = _no_why()
    if is_gone:
        why["edit"] = WAIT_GONE_WORDS
    elif is_ended:
        why["edit"] = WAIT_ENDED_WORDS
    elif is_event:
        # edit_wait refuses a time trigger on an event wait, so say so up front.
        why["edit"] = EVENT_WAIT_WORDS
    return {"can_remove": True, "can_edit": not (is_gone or is_ended), "why_not": why}


def _words(value: object) -> str | None:
    """`value` when it is non-empty text, cut to the words cap."""
    return value[:MAX_WORDS_CHARS] if isinstance(value, str) and value else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _short_text(value: object, limit: int) -> bool:
    return isinstance(value, str) and len(value) <= limit


def _tool_when(value: object) -> dict[str, Any] | None:
    """The tool `when` when it is exactly one of the two contract shapes, else None."""
    if not isinstance(value, dict):
        return None
    kind, text, zone = value.get("kind"), value.get("value"), value.get("tz")
    pattern = {"time_of_day": TIME_OF_DAY, "datetime": DATETIME}.get(kind)
    if pattern is None or not _short_text(text, MAX_WHEN_VALUE_CHARS):
        return None
    if not pattern.fullmatch(text) or not (zone is None or _short_text(zone, MAX_TZ_CHARS)):
        return None
    return {"kind": kind, "value": text, "tz": zone}


def _option(raw: object) -> dict[str, Any] | None:
    """One validated option (`{name, label, type, value}` plus its type's extras), or None."""
    if not isinstance(raw, dict):
        return None
    name, kind, value, label = raw.get("name"), raw.get("type"), raw.get("value"), raw.get("label")
    if not (isinstance(name, str) and OPTION_NAME.fullmatch(name)) or kind not in OPTION_TYPES:
        return None
    if not _short_text(label, MAX_LABEL_CHARS):
        return None
    option: dict[str, Any] = {"name": name, "label": label, "type": kind, "value": value}
    if kind == "bool" and isinstance(value, bool):
        return option
    if kind == "int" and _is_int(value):
        return {**option, **{k: raw[k] for k in ("min", "max") if _is_int(raw.get(k))}}
    if kind == "text" and isinstance(value, str):
        return {
            **option,
            **({"max_chars": raw["max_chars"]} if _is_int(raw.get("max_chars")) else {}),
        }
    choices = raw.get("choices")
    is_choice = kind == "choice" and isinstance(value, str) and isinstance(choices, list)
    if is_choice and len(choices) <= MAX_CHOICES:
        kept = [c for c in choices if _short_text(c, MAX_CHOICE_CHARS)]
        return {**option, "choices": kept} if len(kept) == len(choices) else None
    return None


def _options(raw: object) -> list[dict[str, Any]]:
    """At most 10 valid options; a bad one is dropped."""
    if not isinstance(raw, list):
        return []
    valid = (_option(item) for item in raw[:MAX_OPTIONS])
    return [option for option in valid if option is not None]


def contract_caps(schedule: dict, tool_name: str) -> dict[str, Any]:
    """A tool schedule's capability keys from its (untrusted) fields.

    A v2 row (`version == 2`) is read as the contract says. A v1 row can only pause or run
    (its two flags) and every other action reads "<Tool> doesn't offer this yet".
    """
    is_v2 = schedule.get("version") == CONTRACT_VERSION
    supplied = schedule.get("why_not") if is_v2 else None
    supplied = supplied if isinstance(supplied, dict) else {}
    stock = f"{tool_name} doesn't offer this" + ("" if is_v2 else " yet")
    flags = {key: schedule.get(flag) is True for key, flag in FLAG_FOR.items()}
    if not is_v2:
        flags["remove"] = flags["edit"] = False
    why = {key: None if flags[key] else _words(supplied.get(key)) or stock for key in WHY_KEYS}
    return {
        "can_pause": flags["pause"],
        "can_run_now": flags["run"],
        "can_remove": flags["remove"],
        "can_edit": flags["edit"],
        "why_not": why,
        "when": _tool_when(schedule.get("when")) if is_v2 else None,
        "options": _options(schedule.get("options")) if is_v2 else [],
    }


def _setup_when(value: object) -> dict[str, Any] | None:
    """The setup `when` when it is one of the four shapes (daily times capped at 6)."""
    if not isinstance(value, dict):
        return None
    kind = value.get("kind")
    if kind in ("logon", "other"):
        return {"kind": kind}
    if kind == "interval" and _is_int(value.get("minutes")) and value["minutes"] > 0:
        return {"kind": kind, "minutes": value["minutes"]}
    times = value.get("times")
    if kind == "daily" and isinstance(times, list) and times:
        kept = times[:MAX_SETUP_TIMES]
        if all(isinstance(t, str) and TIME_OF_DAY.fullmatch(t) for t in kept):
            return {"kind": kind, "times": kept}
    return None


def setup_caps(task: dict, platform: str) -> dict[str, Any]:
    """A setup row's capability keys: missing rows can be restored, protected rows can't be
    paused or removed, and only daily and interval triggers can be edited."""
    protected = task.get("protected")
    protected = protected if isinstance(protected, str) and protected else None
    why = _no_why()
    caps: dict[str, Any] = {"is_protected": protected is not None}
    if task.get("state") == "missing":
        why.update(pause=MISSING_WORDS, remove=MISSING_WORDS, edit=MISSING_WORDS)
        off = {"can_pause": False, "can_remove": False, "can_edit": False}
        return {**caps, **off, "can_restore": True, "why_not": why}
    when = _setup_when(task.get("when")) or {"kind": "other"}
    can_edit = when["kind"] in ("daily", "interval")
    if when["kind"] == "logon":
        why["edit"] = LOGON_EDIT_WORDS
    elif not can_edit:
        why["edit"] = OTHER_EDIT_WORDS_LINUX if platform == "linux" else OTHER_EDIT_WORDS
    if protected:
        why.update(pause=protected, remove=protected)
    return {
        **caps,
        "when": when,
        "can_pause": protected is None,
        "can_remove": protected is None,
        "can_edit": can_edit,
        "remove_impact": None if protected else _words(task.get("impact")),
        "why_not": why,
    }
