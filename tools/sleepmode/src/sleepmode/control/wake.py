"""wake_up: sleep mode's wake, behind SleepMode.wake (the CLI, MCP tools, wake task and keeper).

It turns the monitors back on, takes the whiteboard out of its night view, marks the
state awake (so the keeper exits), brings the RGB lights back, removes the wake task and
makes sure the keeper is gone. Every step runs even with no readable state file, and a
step that fails becomes a note, never an error, so a wake always restores what it can.

The screens come first; the rest is bookkeeping done under the state lock. While it
waits for that lock it keeps the screens on. It is never refused: if the lock doesn't
come, it does the same steps without it. Only a wake that holds the lock may mark anything
as no longer owed, because one without it may be saving over a sleep it never read.
"""

import logging
import time
from dataclasses import replace

from sleepmode.config import RELIGHT_S, WAKE_LOCK_TIMEOUT_S
from sleepmode.control.deps import SleepDeps
from sleepmode.control.lock import GAVE_UP, LOCKED
from sleepmode.control.state import SleepState, load_state_quietly, save_state
from sleepmode.control.wake_lighting import bring_lights_back
from sleepmode.control.wake_task import match_wake_task
from sleepmode.screens import DDC_OFF, DPMS_OFF, NIGHT_SKY
from sleepmode.whiteboard_link import WhiteboardUnavailableError

log = logging.getLogger(__name__)


def wake_up(deps: SleepDeps, reason: str, only_session: str | None) -> SleepState:
    """Turn sleep mode off; SleepMode.wake documents the arguments and the result."""
    state = load_state_quietly(deps.state_path)
    if _is_superseded(state, only_session):
        return _ignore(reason, only_session, state)
    newer: list[SleepState] = []  # the state that made waiting pointless
    relit_at: list[float] = []

    def relight_or_give_up() -> bool:
        current = load_state_quietly(deps.state_path)
        if _is_superseded(current, only_session):
            newer.append(current)
            return True
        # The holder may be darkening the screens, and may take minutes or be frozen.
        if not relit_at or time.monotonic() - relit_at[-1] >= RELIGHT_S:
            relit_at.append(time.monotonic())
            _restore_monitors(deps, current, [])
        return False

    with deps.lock(WAKE_LOCK_TIMEOUT_S, relight_or_give_up) as outcome:
        if outcome == GAVE_UP:
            return _ignore(reason, only_session, newer[-1])
        previous = load_state_quietly(deps.state_path)
        if _is_superseded(previous, only_session):
            return _ignore(reason, only_session, previous)
        awake = restore_everything(deps, reason, previous, is_locked=outcome == LOCKED)
        if outcome != LOCKED:
            _restore_monitors(deps, previous, [])  # a sleep may have darkened them since
        return awake


def restore_everything(
    deps: SleepDeps, reason: str, previous: SleepState | None, is_locked: bool = True
) -> SleepState:
    """The wake itself; a failed sleep calls it too, from inside its own lock.

    Args:
        deps: Sleep mode's collaborators.
        reason: Recorded as woke_by.
        previous: The sleep to undo, or None if that isn't known.
        is_locked: False if the state lock never came, so `previous` may be stale.

    Returns:
        The awake state, with notes about anything that couldn't be restored.
    """
    notes: list[str] = []
    _restore_monitors(deps, previous, notes)
    has_hidden = _leave_night_view(deps, previous, notes)
    awake = SleepState(
        is_asleep=False,
        session_id=previous.session_id if previous else "",
        since=previous.since if previous else None,
        monitors=previous.monitors if previous else (),
        woke_at=deps.now().replace(microsecond=0),  # whole seconds, as the file keeps them
        woke_by=reason,
        lighting=previous.lighting if previous else (),
        notes=tuple(notes),
        # With no record it restores: lights left dark all day are the worse mistake.
        lights_off=previous.lights_off if previous else True,
    )
    has_dimmed = awake.lights_off
    if not is_locked:
        awake = _keep_owing(awake)
    _record_wake(deps, awake, notes)
    extra: list[str] = []
    try:
        # Only once the keeper has been told: slow lights or a hung schtasks mustn't hold
        # its black windows up.
        awake = replace(awake, notes=tuple(notes))
        if has_dimmed:
            awake = bring_lights_back(deps, awake, may_clear=is_locked)
        error = match_wake_task(deps, None)
        if error is not None:
            extra.append(f"An earlier wake task may still be registered: {error}")
    finally:
        # Even on Ctrl+C during a slow schtasks: once the state says awake, no later wake
        # knows this keeper's pid, so this is its only backstop.
        _end_keeper(deps, previous)
        if has_hidden and previous is not None and previous.keeper_pid is not None:
            # The keeper's night guard may have asked for the night view after the hide
            # above; it's gone now, so this hide is the last word.
            _leave_night_view(deps, None, extra)
    awake = replace(awake, notes=(*awake.notes, *extra))
    log.info("awake (%s)%s", reason, f"; notes: {awake.notes}" if awake.notes else "")
    return awake


def _keep_owing(awake: SleepState) -> SleepState:
    """What a wake without the lock saves: nothing marked as no longer owed.

    The lights stay marked off, so the next wake restores them and no sleep before it
    saves them as they are. No projector stays recorded, so that wake powers every
    display.
    """
    monitors = tuple(replace(result, is_projector=False) for result in awake.monitors)
    return replace(awake, lights_off=True, monitors=monitors)


def _ignore(reason: str, only_session: str | None, state: SleepState) -> SleepState:
    log.info("ignoring a wake (%s) for an old sleep %s", reason, only_session)
    return state


def _is_superseded(state: SleepState | None, only_session: str | None) -> bool:
    """True if a wake limited to only_session has nothing to do: another sleep is on, or
    none is. A state that can't be read doesn't count."""
    if only_session is None or state is None:
        return False
    return not (state.is_asleep and state.session_id == only_session)


def _record_wake(deps: SleepDeps, state: SleepState, notes: list[str]) -> None:
    """Save the awake state, so the keeper exits and takes its black windows.

    A failed save adds a note to notes instead of raising.
    """
    try:
        save_state(deps.state_path, state)
    except OSError as error:
        # The keeper can't be told. _end_keeper still ends it, and failing that it clears
        # everything on the next input.
        notes.append(
            f"Couldn't record the wake ({error}); if a screen is still black, move the mouse"
        )


def _end_keeper(deps: SleepDeps, previous: SleepState | None) -> None:
    """Make sure the sleep's keeper is gone; it normally exits within a second by itself.

    This runs even when the awake state couldn't be saved. The keeper then never hears
    of the wake and would keep its black windows up until the next input, so it gets the
    same treatment as a keeper that hangs on: stop_keeper gives it the normal wait, then
    ends it only if that pid's creation time still matches the recorded one. A reused
    pid is never touched, and a keeper with no recorded start time is only waited for.
    """
    if previous is not None and previous.keeper_pid is not None:
        deps.stop_keeper(previous.keeper_pid, previous.keeper_created)


def _restore_monitors(deps: SleepDeps, previous: SleepState | None, notes: list[str]) -> None:
    """Power on every display but the recorded projector; note the ones that stay off.

    With no recorded projector that is every display: a fresh pick could land on a
    monitor sleep powered off, and a power-on is harmless for one that's on.
    The projector is known by both its names: another monitor can take its device name.
    """
    try:
        monitors = deps.list_monitors()
    except OSError as error:
        notes.append(f"Couldn't list the displays to turn them on: {error}")
        # Still ask: on Linux this enables every output without needing the list.
        deps.screens.power_on([])
        return
    recorded = previous.monitors if previous is not None else ()
    projectors = {(r.device_name, r.friendly_name) for r in recorded if r.is_projector}
    failures = deps.screens.power_on(
        [m for m in monitors if (m.device_name, m.friendly_name) not in projectors]
    )
    powered_off = {m.device_name: m for m in recorded if m.method in (DDC_OFF, DPMS_OFF)}
    present = {monitor.device_name for monitor in monitors}
    for device, result in powered_off.items():
        # A power button can't undo Linux's dpms; asking Hyprland again can.
        what_next = "run `sleepmode wake` again"
        if result.method == DDC_OFF:
            what_next = "press its power button"
        if device not in present:
            notes.append(f"{result.label} has dropped off the display list; {what_next}")
        elif device in failures:
            notes.append(f"{result.label} didn't turn back on ({failures[device]}); {what_next}")


def _leave_night_view(deps: SleepDeps, previous: SleepState | None, notes: list[str]) -> bool:
    """Ask the whiteboard to leave the night view (a no-op for it outside the night view).

    Returns:
        False if the whiteboard couldn't be reached or refused.
    """
    try:
        deps.whiteboard.hide()
        return True
    except WhiteboardUnavailableError as error:
        log.info("whiteboard hide: %s", error)
        # Only worth telling the owner if this sleep really put the whiteboard in it.
        was_showing = (
            previous is not None
            and previous.is_asleep
            and any(m.method == NIGHT_SKY for m in previous.monitors)
        )
        if was_showing:
            notes.append(f"The whiteboard didn't leave its night view: {error}")
        return False
