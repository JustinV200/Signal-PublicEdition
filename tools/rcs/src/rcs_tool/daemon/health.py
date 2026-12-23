"""HealthAlerts: brief entries for a broken pairing, an unreachable phone, or a crashing sync.

Each fires at most once until it's fixed: re-pair needed (kind `waiting`,
resolved when fixed), phone unreachable for over 30 minutes and gmcli crash
loop and a broken engine (gmcli doctor failing for any reason; kind
`heads_up`). Which are raised, and since when the phone has been
unreachable, survive restarts in .state/health.json. An alert that fails to
log is retried at the next check.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from signal_brief import BriefLogError, BriefPaths, NewEntry, append_entry, resolve_entry
from signal_jsonstate import read_json_object, write_json_atomic

from rcs_tool.config import StatePaths

log = logging.getLogger(__name__)

UNREACHABLE_ALERT_AFTER_S = 30 * 60
REPAIR = "repair"
UNREACHABLE = "unreachable"
CRASH_LOOP = "crash_loop"
ENGINE = "engine"
_UNREACHABLE_SINCE = "unreachable_since"
_SOURCE = "rcs"

ALERTS: dict[str, NewEntry] = {
    REPAIR: NewEntry(
        kind="waiting",
        title="Texts: the pairing with your phone has expired",
        key="rcs-health:repair",
        detail="Run `uv run --project tools/rcs rcs pair` at the PC, then tap the emoji shown.",
        priority="high",
        source=_SOURCE,
    ),
    UNREACHABLE: NewEntry(
        kind="heads_up",
        title="Texts: your phone hasn't been reachable for 30 minutes",
        key="rcs-health:unreachable",
        detail="New texts won't reach the PC until Google Messages on the phone is online again.",
        source=_SOURCE,
    ),
    CRASH_LOOP: NewEntry(
        kind="heads_up",
        title="Texts: the gmcli sync keeps crashing",
        key="rcs-health:crash-loop",
        detail="It exited 5 times in 10 minutes. See tools/rcs/.state/daemon.log.",
        source=_SOURCE,
    ),
    ENGINE: NewEntry(
        kind="heads_up",
        title="Texts: gmcli can't run, so texts aren't syncing",
        key="rcs-health:engine",
        detail=(
            "gmcli doctor keeps failing: missing or mismatched gmcli, timeouts, bad output "
            "or other errors. See `rcs status` and tools/rcs/.state/daemon.log."
        ),
        source=_SOURCE,
    ),
}


@dataclass(frozen=True)
class HealthSignals:
    """What the daemon saw at one check.

    Attributes:
        needs_repair: A session exists but the pairing has expired.
        phone_unreachable: doctor says the phone or relay isn't answering.
        crash_looping: The supervisor's crash-loop test.
        engine_broken: doctor has failed several checks in a row.
    """

    needs_repair: bool
    phone_unreachable: bool
    crash_looping: bool
    engine_broken: bool = False


class HealthAlerts:
    """Raises and clears the health alerts."""

    def __init__(self, paths: StatePaths, brief_paths: BriefPaths) -> None:
        """Args: paths: rcs's state (health.json); brief_paths: the brief's state."""
        self._paths = paths
        self._brief_paths = brief_paths

    def update(self, signals: HealthSignals, now: datetime) -> None:
        """Raise what's newly broken and clear what's fixed.

        Raises:
            StateFileError: health.json can't be read or written.
        """
        state = read_json_object(self._paths.health)
        unreachable_long = self._unreachable_long(state, signals.phone_unreachable, now)
        conditions = {
            REPAIR: signals.needs_repair,
            UNREACHABLE: unreachable_long,
            CRASH_LOOP: signals.crash_looping,
            ENGINE: signals.engine_broken,
        }
        for name, is_broken in conditions.items():
            state[name] = self._settle(name, is_broken, bool(state.get(name)), now)
        write_json_atomic(self._paths.health, state)

    def _unreachable_long(self, state: dict, unreachable: bool, now: datetime) -> bool:
        """Track when unreachability began; True once it has lasted the alert threshold."""
        if not unreachable:
            state.pop(_UNREACHABLE_SINCE, None)
            return False
        since_text = state.setdefault(_UNREACHABLE_SINCE, now.isoformat())
        try:
            since = datetime.fromisoformat(since_text)
        except (TypeError, ValueError):
            state[_UNREACHABLE_SINCE] = now.isoformat()
            return False
        return (now - since).total_seconds() > UNREACHABLE_ALERT_AFTER_S

    def _settle(self, name: str, is_broken: bool, was_raised: bool, now: datetime) -> bool:
        """Log or clear one alert; returns whether it's raised afterwards."""
        if is_broken and not was_raised:
            return self._log(lambda: append_entry(self._brief_paths, ALERTS[name], now), name)
        if not is_broken and was_raised:
            if ALERTS[name].kind == "waiting":
                # A wait stays in the brief until resolved; a missing entry is fine.
                self._log(lambda: resolve_entry(self._brief_paths, ALERTS[name].key, now), name)
            return False
        return was_raised

    def _log(self, write: Callable[[], object], name: str) -> bool:
        """Run one brief write; True if it worked, False (logged) if not."""
        try:
            write()
        except (BriefLogError, ValueError) as error:
            log.warning("health alert %s: brief write failed: %s", name, error)
            return False
        log.info("health alert %s updated in the brief", name)
        return True
