"""The times the daemon and the CLI actually use: config.toml's, with overrides on top.

Pure functions of settings sections and Overrides; the order rule lives here too.
"""

from collections.abc import Mapping
from dataclasses import replace

from trading_desk.config import Cadences, Research
from trading_desk.timers.store import Overrides

PREMARKET_WORDS = "the pre-market run"
EOD_WORDS = "the end-of-day run"
RESEARCH_WORDS = "the research run"


def effective_cadences(cadences: Cadences, overrides: Overrides) -> Cadences:
    """cadences with the pre-market and end-of-day times replaced where overridden."""
    return replace(
        cadences,
        premarket_time=overrides.get("premarket").time or cadences.premarket_time,
        eod_time=overrides.get("eod").time or cadences.eod_time,
    )


def effective_research_time(research: Research, overrides: Overrides) -> str:
    """The research run's "HH:MM": the override, else config.toml's."""
    return overrides.get("research").time or research.time


def order_error(timer_id: str, times: Mapping[str, str], research_on: bool) -> str | None:
    """None while research < pre-market < end-of-day (research only while on), else the
    refusal for `timer_id` in words. `times` maps timer id to "HH:MM" (zero-padded, so
    strings compare as times)."""
    research, premarket, eod = times["research"], times["premarket"], times["eod"]
    if premarket < eod and (not research_on or research < premarket):
        return None
    if timer_id == "research":
        return f"{RESEARCH_WORDS} must be before {PREMARKET_WORDS} ({premarket})"
    if timer_id == "eod":
        return f"{EOD_WORDS} must be after {PREMARKET_WORDS} ({premarket})"
    if research_on:
        return (
            f"{PREMARKET_WORDS} must be after {RESEARCH_WORDS} ({research}) "
            f"and before {EOD_WORDS} ({eod})"
        )
    return f"{PREMARKET_WORDS} must be before {EOD_WORDS} ({eod})"
