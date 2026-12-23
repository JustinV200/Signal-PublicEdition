"""The settings dataclasses, their limits and defaults, and the model choices the page offers."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from jobhunt_tool.settings.model_ceiling import (
    TIERS,
    Capped,
    cap_model,
    ceiling_file_for,
    model_tier,
    read_ceiling,
)

PER_RUN = (1, 10)
SEARCH_ROUNDS = (1, 5)
MAX_TIMES = 6
EVERY_HOURS = (2, 3, 4, 6, 8, 12)
MAX_CHIPS = 10
CHIP_CHARS = 60
NOTE_CHARS = 500
MAX_NOTES = 30
# The plain words for each experience level ("" in config.toml means not set).
LEVELS = {
    "internship": "Internship or placement",
    "new_grad": "New graduate or entry level",
    "mid": "Mid level",
    "senior": "Senior",
    "any": "Any level",
}
# The built-in job sources and what each covers. Anything else is a site the user names.
SOURCES = {
    "web-search": "The agent searches the web for your roles and places; any field, any country.",
    "company-boards": (
        "A scan of the job boards of the companies in boards.csv (Greenhouse, Ashby, Lever,"
        " Workday); any field those companies hire for, but the starter list (off unless"
        " your runbook turns it on) is mostly US tech companies."
    ),
    "tech-sites": (
        'Built In, Hacker News "Who is hiring?" and Y Combinator; software and startup jobs,'
        " mostly US."
    ),
    "runbook": "The sources you wrote into your own runbook's Discover section.",
}
MAX_SOURCES = 10
SOURCE_CHARS = 200
# [scan] lists: title_words and exclude_words, then searches.
MAX_WORDS = 30
MAX_SEARCHES = 10
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MODELS = ("sonnet", "opus", "haiku", "fable")
RECOMMENDED_MODEL = "sonnet"
RECOMMENDED_REASON = "Form filling and tailoring; Opus isn't worth the cost."
# The owner's model ceiling, in the main checkout (tests monkeypatch this).
CEILING_FILE = ceiling_file_for(Path(__file__))

# The limits block of `show --json`.
LIMITS = {
    "per_run": list(PER_RUN),
    "search_rounds": list(SEARCH_ROUNDS),
    "max_times": MAX_TIMES,
    "every_hours": list(EVERY_HOURS),
    "max_chips": MAX_CHIPS,
    "chip_chars": CHIP_CHARS,
    "note_chars": NOTE_CHARS,
    "max_notes": MAX_NOTES,
    "max_sources": MAX_SOURCES,
    "source_chars": SOURCE_CHARS,
    "max_words": MAX_WORDS,
    "max_searches": MAX_SEARCHES,
    "days": list(DAYS),
}


@dataclass(frozen=True)
class ScheduleSettings:
    """When runs start: set `times`, or every `every_hours` from `start` to `end`, on `days`."""

    mode: str
    times: tuple[str, ...]
    days: tuple[str, ...]
    every_hours: int
    start: str
    end: str


@dataclass(frozen=True)
class PauseSettings:
    """Whether runs skip: the `paused` flag, or any date before `until`."""

    paused: bool
    until: date | None

    def until_after(self, today: date) -> date | None:
        """`until` while it's still in the future, else None (a past date counts as unset)."""
        return self.until if self.until and self.until > today else None

    def is_paused(self, today: date) -> bool:
        """True when runs should skip today."""
        return self.paused or self.until_after(today) is not None


@dataclass(frozen=True)
class RunSettings:
    """What one run does.

    `locations`, `roles`, `field`, `level` and `sources` have no default (load.require_run).
    """

    per_run: int
    search_rounds: int
    model: str
    locations: tuple[str, ...]
    roles: tuple[str, ...]
    field: str
    level: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class ScanSettings:
    """The board scan's own words; an empty list is made from the roles and level."""

    title_words: tuple[str, ...]
    exclude_words: tuple[str, ...]
    searches: tuple[str, ...]


@dataclass(frozen=True)
class ApplicantSettings:
    """Who applies. No default: a run stops until both are set (load.require_applicant)."""

    account_email: str
    base_resume: str


@dataclass(frozen=True)
class Settings:
    """Everything config.toml holds."""

    schedule: ScheduleSettings
    pause: PauseSettings
    run: RunSettings
    applicant: ApplicantSettings
    scan: ScanSettings


# Must equal config.example.toml (a test guards the drift).
DEFAULTS = Settings(
    schedule=ScheduleSettings(
        mode="times",
        times=("09:00", "14:00", "20:00"),
        days=DAYS,
        every_hours=3,
        start="09:00",
        end="21:00",
    ),
    pause=PauseSettings(paused=False, until=None),
    run=RunSettings(
        per_run=5,
        search_rounds=2,
        model="opus",
        locations=(),
        roles=(),
        field="",
        level="",
        sources=(),
    ),
    applicant=ApplicantSettings(account_email="", base_resume=""),
    scan=ScanSettings(title_words=(), exclude_words=(), searches=()),
)


def run_model(settings: Settings) -> Capped:
    """The model a run uses, capped at the model ceiling (read at each call)."""
    return cap_model(settings.run.model, CEILING_FILE)


def model_choices() -> list[dict]:
    """The page's model options: value, label, why recommended, and why disabled (or None)."""
    ceiling = read_ceiling(CEILING_FILE)
    return [
        {
            "value": name,
            "label": f"{name} (recommended)" if name == RECOMMENDED_MODEL else name,
            "reason": RECOMMENDED_REASON if name == RECOMMENDED_MODEL else None,
            "disabled_reason": (
                f"above the model ceiling ({ceiling}), set in Settings > Models"
                if ceiling and model_tier(name) > TIERS[ceiling]
                else None
            ),
        }
        for name in MODELS
    ]
