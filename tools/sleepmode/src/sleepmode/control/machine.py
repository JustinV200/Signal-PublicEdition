"""SleepMode: the sleep / wake / status state machine behind the CLI and the MCP tools.

The state file is the truth, and it says what is about to happen before it happens.
Sleep saves its claim (the wake time, the projector, the lights going off), sets the
wake task, turns the RGB lights off and starts the keeper, and only then darkens every
display but the projector (DDC/CI power-off, else a black window the keeper opens) and
asks the whiteboard for its night view (else the keeper covers the projector, and the
whiteboard daemon is started if it's down). So input is watched before anything goes
dark. A sleep over a sleep keeps the keeper, the session and the projector. If anything
fails after the claim, it wakes everything back up, so no screen is left dark without a
keeper to wake it. Sleep, wake (control.wake) and the wake-time changes run one at a
time, across processes, under the state lock (control/lock.py). Nothing here ever
sleeps, hibernates or logs off the PC.
"""

import logging
from dataclasses import dataclass, replace
from datetime import datetime

from signal_displays import Monitor

from sleepmode.config import DARKEN_GRACE_S, EDIT_LOCK_TIMEOUT_S
from sleepmode.control.claim import choose_wake_at, claim_sleep, still_off
from sleepmode.control.deps import SleepDeps, is_really_asleep
from sleepmode.control.lock import LOCKED, REFUSALS
from sleepmode.control.projector_step import darken_projector, split_for_sleep
from sleepmode.control.state import (
    SleepState,
    StateFileError,
    load_state,
    load_state_patiently,
    save_state,
)
from sleepmode.control.wake import restore_everything, wake_up
from sleepmode.control.wake_task import match_wake_task
from sleepmode.keeper import KeeperOptions, KeeperProcess
from sleepmode.schedule import parse_wake_time, require_future
from sleepmode.screens import MonitorResult

log = logging.getLogger(__name__)

LOST_RECORD_NOTE = "Sleep mode's record couldn't be read, so an earlier wake time may be lost."


class SleepModeError(RuntimeError):
    """Sleep mode couldn't do what was asked (the message says what to do)."""


@dataclass(frozen=True)
class SleepStatus:
    """status()'s answer: the recorded state, and whether its keeper is really running."""

    state: SleepState | None
    is_keeper_running: bool


class SleepMode:
    """Turns sleep mode on and off."""

    def __init__(self, deps: SleepDeps) -> None:
        """Wire the state machine to its collaborators (real ones from sleepmode.wiring)."""
        self._deps = deps

    def sleep(self, wake_at: str | None = None) -> SleepState:
        """Turn sleep mode on, or update it if it's already on.

        Args:
            wake_at: When to wake ("07:00", "7am", ISO date-time). None keeps the
                pending wake time if sleep mode is already on (even one just passed,
                while its keeper is running), else sets none.

        Returns:
            The new state, with each display's result and any notes.

        Raises:
            ValueError: wake_at can't be read or has passed (nothing was changed).
            SleepModeError: Another command held the lock too long, or the displays
                couldn't be listed, or the state couldn't be read or saved (nothing was
                changed), or a later step failed or the keeper didn't stay up (everything
                is woken back up first).
        """
        # Parsed before the wait: parsed after it, "07:00" could have become tomorrow.
        wake_time = parse_wake_time(wake_at, self._deps.now()) if wake_at else None
        with self._deps.lock(EDIT_LOCK_TIMEOUT_S, None) as outcome:
            if outcome != LOCKED:
                raise SleepModeError(REFUSALS[outcome])
            return self._sleep_locked(wake_time)

    def wake(self, reason: str = "request", only_session: str | None = None) -> SleepState:
        """Turn sleep mode off: monitors on, whiteboard back, wake task gone, keeper stopped.

        Every step runs even when the state file is missing or corrupt, and a step
        that fails is logged and noted, never fatal, so this always restores what it can.

        Args:
            reason: Recorded as woke_by ("request", "schedule", "input", ...).
            only_session: Skip the wake if the state file names another sleep, or says
                awake (the keeper passes its own, so a keeper that was replaced can't wake
                a newer sleep). A state file that can't be read doesn't stop it: screens
                left dark are the worse mistake.

        Returns:
            The awake state, with notes about anything that couldn't be restored.
        """
        return wake_up(self._deps, reason, only_session)

    def status(self) -> SleepStatus:
        """The recorded state, and whether it's really asleep (its keeper is running).

        Raises:
            SleepModeError: The state file can't be read.
        """
        try:
            state = load_state(self._deps.state_path)
        except (StateFileError, OSError) as error:
            raise SleepModeError(f"can't read sleep mode's state: {error}") from error
        return SleepStatus(state, is_really_asleep(self._deps, state))

    def _sleep_locked(self, wake_time: datetime | None) -> SleepState:
        """sleep()'s body, run holding the lock. Up to the claim it only refuses."""
        deps = self._deps
        now = deps.now()
        if wake_time is not None:
            require_future(wake_time, now)
        monitors = self._list_monitors()
        previous, is_corrupt = self._read_previous()
        is_update = is_really_asleep(deps, previous)
        # Whether it's being updated or was interrupted, a sleep that was on is built upon.
        base = previous if previous is not None and previous.is_asleep else SleepState(True)
        projector, others = split_for_sleep(base.monitors, monitors, deps.projector_match)
        wake_at = choose_wake_at(wake_time, base, is_update, now)
        claim = claim_sleep(base, projector, wake_at, now, is_update)
        self._save_claim(claim)
        notes = [LOST_RECORD_NOTE] if is_corrupt else []
        may_snapshot = not is_corrupt and not (previous is not None and previous.lights_off)
        state = claim
        try:
            self._set_wake_task(wake_at, now, notes)
            # Before the screens go dark, so a lighting step that hangs leaves them lit.
            lights = deps.lighting.off(may_snapshot=may_snapshot)
            if not is_update:
                # Before the screens go dark too: input is watched from here on.
                keeper = self._start_keeper(claim.session_id, projector)
                state = replace(claim, keeper_pid=keeper.pid, keeper_created=keeper.created)
                self._save_held(state)
            darkened = self._darken(others, projector, now, notes)
            state = replace(
                state,
                monitors=(*darkened, *still_off(claim.monitors, monitors)),
                lighting=lights.lines,
                notes=(*notes, *lights.notes),
            )
            self._save_held(state)
        except Exception as error:
            # Whatever broke, screens left dark with no keeper would lock the owner out.
            self._roll_back(state)
            raise SleepModeError(f"couldn't start sleep mode: {error}") from error
        except BaseException:
            self._roll_back(state)  # Ctrl+C mid-sleep: the same dark screens
            raise
        return state

    def _read_previous(self) -> tuple[SleepState | None, bool]:
        """The state this sleep starts from, and whether the file was corrupt."""
        try:
            return load_state_patiently(self._deps.state_path), False
        except StateFileError as error:
            log.warning("ignoring a corrupt state file: %s", error)
            return None, True
        except OSError as error:
            raise SleepModeError(
                f"couldn't read sleep mode's state: {error}; nothing changed"
            ) from error

    def _save_claim(self, claim: SleepState) -> None:
        try:
            save_state(self._deps.state_path, claim)
        except OSError as error:
            raise SleepModeError(
                f"couldn't save sleep mode's state: {error}; nothing changed"
            ) from error

    def _save_held(self, state: SleepState) -> None:
        """Save `state` only if the file still says this session is asleep, with its keeper
        alive: a wake that went ahead without the lock may have ended it.

        Raises:
            SleepModeError: It no longer does.
            StateFileError, OSError: The file couldn't be read or saved.
        """
        current = load_state_patiently(self._deps.state_path)
        if current is None or not current.is_asleep or current.session_id != state.session_id:
            raise SleepModeError("a wake arrived while sleep mode was starting")
        if not is_really_asleep(self._deps, state):
            raise SleepModeError("the keeper exited while sleep mode was starting")
        save_state(self._deps.state_path, state)

    def _roll_back(self, failed: SleepState) -> None:
        """Wake everything after a sleep that failed part-way (the lights included), which
        ends its keeper. Best effort: the sleep's own error is what gets reported, so a
        wake that fails too is only logged (and leaves the keeper up to wake on input).
        """
        try:
            # The wake body itself: the lock is already held.
            restore_everything(self._deps, "sleep failed", failed)
        except Exception:
            log.exception("couldn't wake everything after the failed sleep")

    def _list_monitors(self) -> list[Monitor]:
        try:
            return self._deps.list_monitors()
        except OSError as error:
            raise SleepModeError(f"couldn't list the displays: {error}") from error

    def _set_wake_task(self, wake_at: datetime | None, now: datetime, notes: list[str]) -> None:
        """Make the wake task match. A kept time that has passed is left to ring."""
        if wake_at is not None and wake_at <= now:
            return
        error = match_wake_task(self._deps, wake_at)
        if error is None:
            return
        if wake_at is None:
            notes.append(f"An earlier wake task may still be registered: {error}")
        else:
            notes.append(
                f"The wake task couldn't be set, so only the keeper will wake the screens: {error}"
            )

    def _darken(
        self,
        others: list[Monitor],
        projector: Monitor | None,
        now: datetime,
        notes: list[str],
    ) -> list[MonitorResult]:
        """Power off (or black out) every display but the projector, then the projector."""
        results = self._deps.screens.power_off(others)
        if projector is not None:
            result, note = darken_projector(self._deps, projector, now)
            results.append(result)
            if note is not None:
                notes.append(note)
        return results

    def _start_keeper(self, session_id: str, projector: Monitor | None) -> KeeperProcess:
        """Start the keeper of the sleep that was just claimed.

        Raises:
            OSError: The keeper didn't start or stay up.
        """
        rect = None
        if projector is not None:
            rect = (projector.x, projector.y, projector.width, projector.height)
        # No rects: the keeper reads them from the state once the screens are dark. The
        # projector's display is held on whatever covers it: one the display timeout
        # switches off may need its remote to come back (see README).
        options = KeeperOptions(
            session_id,
            (),
            keep_display_on=projector is not None,
            grace_s=self._deps.grace_s + DARKEN_GRACE_S,
            projector=rect,
        )
        return self._deps.start_keeper(options)
