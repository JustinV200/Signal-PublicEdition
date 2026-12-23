"""Move or remove the pending wake while asleep, without waking anything.

Both keep the sleep going (same session_id, so the keeper keeps running and the screens
stay dark). Under the state lock they save the new wake_at, which the keeper follows,
and then make the wake task match.
"""

import dataclasses
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sleepmode.config import EDIT_LOCK_TIMEOUT_S
from sleepmode.control.deps import SleepDeps, is_really_asleep
from sleepmode.control.lock import LOCKED, REFUSALS
from sleepmode.control.state import SleepState, StateFileError, load_state_patiently, save_state
from sleepmode.control.wake_task import match_wake_task
from sleepmode.schedule import parse_wake_time, require_future


class WakeEditError(RuntimeError):
    """The change couldn't be made, or only partly; the message is the words for the owner."""


def move_wake(deps: SleepDeps, when_text: str) -> SleepState:
    """Move the wake to `when_text` (anything parse_wake_time takes) and return the new state.

    Raises:
        WakeEditError: Sleep mode is off or busy, or the state couldn't be read or saved
            (nothing changed), or the wake task couldn't be changed (the state was).
        ValueError: The time can't be read or has passed.
    """
    when = parse_wake_time(when_text, deps.now())
    with _locked(deps):
        require_future(when, deps.now())  # it may have passed while waiting
        return _change(deps, _asleep_state(deps), when)


def drop_wake(deps: SleepDeps) -> SleepState:
    """Clear wake_at and delete the wake task; sleep mode stays on. Returns the new state.

    Raises:
        WakeEditError: As move_wake, and when there's no wake to drop.
    """
    with _locked(deps):
        state = _asleep_state(deps)
        if state.wake_at is None:
            raise WakeEditError("no schedule 'wake': no wake time is set")
        return _change(deps, state, None)


@contextmanager
def _locked(deps: SleepDeps) -> Iterator[None]:
    """Hold the state lock for the block, or refuse the way sleep does."""
    with deps.lock(EDIT_LOCK_TIMEOUT_S, None) as outcome:
        if outcome != LOCKED:
            raise WakeEditError(REFUSALS[outcome])
        yield


def _asleep_state(deps: SleepDeps) -> SleepState:
    try:
        state = load_state_patiently(deps.state_path)
    except (StateFileError, OSError) as error:
        raise WakeEditError(
            f"couldn't read sleep mode's state: {error}; nothing changed"
        ) from error
    if state is None or not is_really_asleep(deps, state):
        raise WakeEditError("no schedule 'wake': sleep mode is off")
    return state


def _change(deps: SleepDeps, state: SleepState, wake_at: datetime | None) -> SleepState:
    """Save the new wake time, then match the task to it."""
    changed = dataclasses.replace(state, wake_at=wake_at)
    try:
        save_state(deps.state_path, changed)
    except OSError as error:
        raise WakeEditError(f"couldn't save the sleep state: {error}; nothing changed") from error
    error = match_wake_task(deps, wake_at)
    if error is not None:
        raise WakeEditError(
            f"the wake time is changed, but its wake task couldn't be: {error}. "
            "The screens may also come back at the old time"
        )
    return changed
