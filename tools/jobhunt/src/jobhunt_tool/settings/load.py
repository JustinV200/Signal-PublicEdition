"""Reads and validates config.toml. Missing keys take defaults; bad values raise ConfigError."""

import re
import tomllib
from dataclasses import replace
from datetime import date
from pathlib import Path

from jobhunt_tool.paths import CONFIG_PATH
from jobhunt_tool.settings.model import (
    CHIP_CHARS,
    DAYS,
    DEFAULTS,
    EVERY_HOURS,
    LEVELS,
    MAX_CHIPS,
    MAX_SEARCHES,
    MAX_SOURCES,
    MAX_TIMES,
    MAX_WORDS,
    MODELS,
    PER_RUN,
    SEARCH_ROUNDS,
    SOURCE_CHARS,
    ApplicantSettings,
    PauseSettings,
    RunSettings,
    ScanSettings,
    ScheduleSettings,
    Settings,
)

_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+$")
# A file name in the resume folder, never a path.
_RESUME_NAME = re.compile(r"^[^/\\:\x00-\x1f]+\.docx$", re.IGNORECASE)


class ConfigError(ValueError):
    """config.toml is unreadable or a value is out of range; the words name the key."""


def _fail(section: str, key: str, rule: str) -> ConfigError:
    return ConfigError(f"config.toml: [{section}] {key} must be {rule}")


def _int(section: str, data: dict, key: str, default: int, allowed: tuple, rule: str) -> int:
    value = data.get(key, default)
    ok = isinstance(value, int) and not isinstance(value, bool) and value in allowed
    if not ok:
        raise _fail(section, key, rule)
    return value


def _ranged(section: str, data: dict, key: str, default: int, bounds: tuple[int, int]) -> int:
    allowed = tuple(range(bounds[0], bounds[1] + 1))
    return _int(section, data, key, default, allowed, f"{bounds[0]} to {bounds[1]}")


def _clock(section: str, data: dict, key: str, default: str) -> str:
    value = data.get(key, default)
    if not isinstance(value, str) or not _CLOCK.match(value):
        raise _fail(section, key, "a time like 09:00")
    return value


def _choice(section: str, data: dict, key: str, default: str, choices: tuple) -> str:
    value = data.get(key, default)
    if value not in choices:
        raise _fail(section, key, "one of " + ", ".join(map(str, choices)))
    return value


def _strings(section: str, data: dict, key: str, default: tuple) -> list:
    value = data.get(key, list(default))
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise _fail(section, key, "a list of text")
    return value


def _schedule(data: dict) -> ScheduleSettings:
    base = DEFAULTS.schedule
    times = _strings("schedule", data, "times", base.times)
    if not (1 <= len(times) <= MAX_TIMES) or len(set(times)) != len(times):
        raise _fail("schedule", "times", f"1 to {MAX_TIMES} different times")
    if not all(_CLOCK.match(t) for t in times):
        raise _fail("schedule", "times", "times like 09:00")
    days = _strings("schedule", data, "days", base.days)
    if not days or len(set(days)) != len(days) or not set(days) <= set(DAYS):
        raise _fail("schedule", "days", "at least one different day of mon to sun")
    start = _clock("schedule", data, "start", base.start)
    end = _clock("schedule", data, "end", base.end)
    mode = _choice("schedule", data, "mode", base.mode, ("times", "every"))
    # start < end only matters when runs are generated from it.
    if mode == "every" and start >= end:
        raise _fail("schedule", "start", "before end")
    every_rule = "one of " + ", ".join(map(str, EVERY_HOURS))
    return ScheduleSettings(
        mode=mode,
        times=tuple(sorted(times)),
        days=tuple(d for d in DAYS if d in days),
        every_hours=_int(
            "schedule", data, "every_hours", base.every_hours, EVERY_HOURS, every_rule
        ),
        start=start,
        end=end,
    )


def _pause(data: dict) -> PauseSettings:
    paused = data.get("paused", False)
    if not isinstance(paused, bool):
        raise _fail("pause", "paused", "true or false")
    raw = data.get("until", "")
    try:
        until = date.fromisoformat(raw) if raw else None
    except (TypeError, ValueError):
        raise _fail("pause", "until", "empty or a date like 2026-12-20") from None
    return PauseSettings(paused=paused, until=until)


def _is_chip(text: str, chars: int = CHIP_CHARS) -> bool:
    return 1 <= len(text) <= chars and not _CONTROL.search(text) and ";" not in text


def _chips(
    section: str, data: dict, key: str, limits: tuple[int, int] = (MAX_CHIPS, CHIP_CHARS)
) -> tuple[str, ...]:
    """A list of different short texts. `limits`: (most items, most characters in one)."""
    most, chars = limits
    chips = [c.strip() for c in _strings(section, data, key, ())]
    if not chips:
        return ()  # unset
    rule = f"1 to {most} different texts of 1 to {chars} characters, without ';'"
    if len(chips) > most or len({c.lower() for c in chips}) != len(chips):
        raise _fail(section, key, rule)
    if not all(_is_chip(chip, chars) for chip in chips):
        raise _fail(section, key, rule)
    return tuple(chips)


def _field(data: dict) -> str:
    value = data.get("field", "")
    if not isinstance(value, str) or (value.strip() and not _is_chip(value.strip())):
        raise _fail("run", "field", f"a text of 1 to {CHIP_CHARS} characters, without ';'")
    return value.strip()


def _scan(data: dict) -> ScanSettings:
    return ScanSettings(
        title_words=_chips("scan", data, "title_words", (MAX_WORDS, CHIP_CHARS)),
        exclude_words=_chips("scan", data, "exclude_words", (MAX_WORDS, CHIP_CHARS)),
        searches=_chips("scan", data, "searches", (MAX_SEARCHES, CHIP_CHARS)),
    )


def _run(data: dict) -> RunSettings:
    base = DEFAULTS.run
    return RunSettings(
        per_run=_ranged("run", data, "per_run", base.per_run, PER_RUN),
        search_rounds=_ranged("run", data, "search_rounds", base.search_rounds, SEARCH_ROUNDS),
        model=_choice("run", data, "model", base.model, MODELS),
        locations=_chips("run", data, "locations"),
        roles=_chips("run", data, "roles"),
        field=_field(data),
        level=_choice("run", data, "level", base.level, ("", *LEVELS)),
        # A built-in id (SOURCES) or any name or address the user types.
        sources=_chips("run", data, "sources", (MAX_SOURCES, SOURCE_CHARS)),
    )


def _applicant(data: dict) -> ApplicantSettings:
    values = {key: data.get(key, "") for key in ("account_email", "base_resume")}
    for key, value in values.items():
        if not isinstance(value, str):
            raise _fail("applicant", key, "text")
    return ApplicantSettings(**{key: value.strip() for key, value in values.items()})


def require_applicant(settings: Settings) -> ApplicantSettings:
    """The applicant's values, for a run or a helper that needs them.

    Raises ConfigError naming the key that is missing or unusable. Loading doesn't check, so
    the console page still opens while they are unset.
    """
    applicant = settings.applicant
    for key, value, pattern, rule in (
        ("account_email", applicant.account_email, _EMAIL, "set to an email address"),
        ("base_resume", applicant.base_resume, _RESUME_NAME, "set to a .docx file name"),
    ):
        if not pattern.match(value):
            raise _fail("applicant", key, f"{rule} (see config.example.toml)")
    return applicant


def missing_values(settings: Settings) -> list[str]:
    """The plain names of everything a run needs that isn't set yet."""
    run, applicant = settings.run, settings.applicant
    needed = (
        ("account email", applicant.account_email),
        ("base resume", applicant.base_resume),
        ("field", run.field),
        ("experience level", run.level),
        ("job sources", run.sources),
        ("places", run.locations),
        ("roles", run.roles),
    )
    return [name for name, value in needed if not value]


def not_set_up(names: list[str]) -> ConfigError:
    """The refusal for unset values, saying where to set them."""
    listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    return ConfigError(
        f"Not set up yet: fill in your {listed} on the console's Job hunt page, or run"
        " `setup jobhunt`. Nothing was searched."
    )


def require_run(settings: Settings) -> None:
    """Check everything a run needs (`missing_values`, then the applicant's values).

    Raises ConfigError naming every missing value, or the first unusable applicant key.
    """
    missing = missing_values(settings)
    if missing:
        raise not_set_up(missing)
    require_applicant(settings)


def parse_settings(data: dict) -> Settings:
    """Build Settings from parsed TOML. Missing keys take defaults, unknown keys are ignored.

    Raises ConfigError (words name the key) on a bad value or section.
    """
    sections = {}
    for name in ("schedule", "pause", "run", "applicant", "scan"):
        section = data.get(name, {})
        if not isinstance(section, dict):
            raise ConfigError(f"config.toml: [{name}] must be a table")
        sections[name] = section
    return replace(
        DEFAULTS,
        schedule=_schedule(sections["schedule"]),
        pause=_pause(sections["pause"]),
        run=_run(sections["run"]),
        applicant=_applicant(sections["applicant"]),
        scan=_scan(sections["scan"]),
    )


def load_settings(path: Path = CONFIG_PATH) -> Settings:
    """Read config.toml. A missing file gives DEFAULTS.

    Raises ConfigError on unparsable TOML or bad values.
    """
    if not path.exists():
        return DEFAULTS
    return parse_settings(read_toml(path))


def read_toml(path: Path) -> dict:
    """The file's TOML as a dict. Raises ConfigError when it can't be parsed."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
        raise ConfigError(f"config.toml: can't be read ({err})") from None
