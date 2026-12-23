"""Duck music (lower other apps' per-session volume) while Claude speaks.

Fades the configured processes' audio sessions (default Spotify.exe) to
`level` times their volume and back; the voice output wraps speech in
`ducker.ducked()`. Everything is keyed by app id (no process id), because
sessions come and go when an app restarts and the system brings it back at its
last, ducked, per-app volume. Within a run each stream gets back its own volume;
a stream that is new gets the app's. Apps that couldn't be restored become
leftovers in `.cache/ducking.json`; the next duck (or the next Ducker, after a
crash) puts back any still at their ducked level, or part way there if a fade
was cut short. Best effort: nothing here raises, failures are logged, and
duck/restore share a lock.
"""

import contextlib
import dataclasses
import logging
import threading
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from audiohub.audio.ducking.app_session import AppSession
from audiohub.audio.ducking.backend import com_initialized, find_sessions
from audiohub.audio.ducking.fade import FadePlan, fade_volumes
from audiohub.audio.ducking.saved_volumes import (
    SavedVolume,
    delete_saved_volumes,
    load_saved_volumes,
    save_volumes,
)
from audiohub.audio.ducking.stream_volumes import (
    capture_volume,
    is_left_ducked,
    keep_user_levels,
    restore_volumes,
    set_balance,
)
from audiohub.config import CACHE_DIR, DuckingSettings

logger = logging.getLogger(__name__)

DUCKING_STATE_PATH = CACHE_DIR / "ducking.json"


class Ducker:
    """Fades target apps' session volume down and back up.

    `duck()` and `restore()` block for about `fade_ms`, so async callers
    should run them in an executor. They're safe to call from any thread.
    """

    def __init__(self, settings: DuckingSettings, state_path: Path = DUCKING_STATE_PATH) -> None:
        """Create a ducker, first restoring volumes a crashed run left ducked.

        Args:
            settings: Target process names, duck level, fade time, enabled flag.
            state_path: Where captures and leftovers are saved.
        """
        self._settings = settings
        self._state_path = state_path
        self._lock = threading.Lock()
        # app_id -> volumes for apps this run holds ducked, until the next restore.
        self._captured: dict[str, SavedVolume] = {}
        # app_id -> volumes not yet restored (earlier run, or app absent at
        # restore); restored only while still where ducking left them.
        self._leftovers = load_saved_volumes(state_path)
        self._has_logged_no_sessions = False
        if self._leftovers:
            with self._lock:
                _run_with_com(
                    lambda: self._recover_leftovers(self._find_sessions_by_app()),
                    "could not restore music volume left ducked by an earlier run",
                )

    @property
    def is_ducked(self) -> bool:
        """Whether this Ducker currently holds any app at a ducked volume."""
        return bool(self._captured)

    def duck(self) -> None:
        """Fade target apps to `level` times their volume. Never raises.

        Calling it again while ducked leaves the apps already held as they are.
        Does nothing (and logs once) when no target process has an audio session.
        """
        if not self._settings.enabled:
            return
        with self._lock:
            if not _run_with_com(self._duck_sessions, "music ducking failed; restoring volume"):
                self._restore_locked()

    def restore(self) -> None:
        """Put every ducked app back to its original volume. Never raises.

        A stream the user set to another level meanwhile is left there.

        If the sessions can't be listed, the captures are kept so a later
        `restore()` can retry.
        """
        with self._lock:
            self._restore_locked()

    @contextlib.contextmanager
    def ducked(self) -> Iterator[None]:
        """Duck for the duration of the block, and restore even if it raises."""
        try:
            self.duck()
            yield
        finally:
            self.restore()

    def _restore_locked(self) -> None:
        if self._captured:
            message = "could not restore music volume; will retry"
            _run_with_com(self._restore_sessions, message, log=logger.error)

    def _find_sessions_by_app(self) -> dict[str, list[AppSession]]:
        sessions_by_app: dict[str, list[AppSession]] = {}
        for session in find_sessions(self._settings.processes):
            sessions_by_app.setdefault(session.app_id, []).append(session)
        return sessions_by_app

    def _duck_sessions(self) -> None:
        sessions_by_app = self._find_sessions_by_app()
        self._recover_leftovers(sessions_by_app)
        if not sessions_by_app:
            self._log_no_sessions_once()
            return
        for app_id in sessions_by_app:
            # A leftover still here couldn't be put back just now: hold it, so
            # this speech's restore resolves it.
            if app_id in self._leftovers:
                self._captured[app_id] = self._leftovers.pop(app_id)
        # An app already held is left alone: ducking it again would hide a level
        # the user set meanwhile.
        new = {app: s for app, s in sessions_by_app.items() if app not in self._captured}
        if new:
            self._fade_down(new)

    def _fade_down(self, sessions_by_app: dict[str, list[AppSession]]) -> None:
        plan: FadePlan = []
        for app_id, sessions in sessions_by_app.items():
            saved = self._captured[app_id] = capture_volume(sessions, self._settings.level)
            plan.extend((s.volume, s.volume.GetMasterVolume(), saved.ducked) for s in sessions)
        # Saved as fading first: if the fade is cut short (the app leaves, the
        # hub dies), any level part way down still counts as ducking's.
        self._save_fading(sessions_by_app, is_fading=True)
        fade_volumes(plan, self._settings.fade_ms)
        self._duck_late_streams(sessions_by_app)
        self._save_fading(sessions_by_app, is_fading=False)

    def _duck_late_streams(self, listed: dict[str, list[AppSession]]) -> None:
        # A stream opened during the fade wasn't in the plan. It's too new for
        # the user to have set it, so it's ducked whatever level it started at.
        now = self._find_sessions_by_app()
        for app_id, sessions in listed.items():
            known = {s.stream_id for s in sessions}
            for session in now.get(app_id, []):
                if session.stream_id not in known:
                    session.volume.SetMasterVolume(self._captured[app_id].ducked, None)

    def _save_fading(self, app_ids: Iterable[str], is_fading: bool) -> None:
        for app_id in app_ids:
            self._captured[app_id] = dataclasses.replace(
                self._captured[app_id], is_fading=is_fading
            )
        self._save_state()

    def _recover_leftovers(self, sessions_by_app: dict[str, list[AppSession]]) -> None:
        present = {app: saved for app, saved in self._leftovers.items() if app in sessions_by_app}
        if not present:
            return
        for app_id, saved in present.items():
            # A session at any other level was changed by the user: leave it.
            ours = [s for s in sessions_by_app[app_id] if is_left_ducked(s, saved)]
            restore_volumes(ours, saved)
        for app_id in self._put_back(present):
            del self._leftovers[app_id]
        self._save_state()

    def _restore_sessions(self) -> None:
        listed = self._find_sessions_by_app()
        present = {app: listed[app] for app in self._captured if app in listed}
        # Judged before anything is marked fading: a stream at any other level
        # now was set by the user, and that level becomes what it goes back to.
        # Saved, so it holds through a hub that dies or a restore that retries.
        for app_id, sessions in present.items():
            self._captured[app_id] = keep_user_levels(sessions, self._captured[app_id])
        self._save_fading(present, is_fading=True)
        self._fade_back(present)
        done = self._put_back(self._captured)
        self._leftovers.update({a: s for a, s in self._captured.items() if a not in done})
        self._captured = {}
        self._save_state()

    def _fade_back(self, sessions_by_app: dict[str, list[AppSession]]) -> None:
        try:
            plan: FadePlan = []
            for app_id, sessions in sessions_by_app.items():
                for session in sessions:
                    target = self._captured[app_id].volume_for(session.stream_id)
                    set_balance(session.volume, target.balance)
                    now = session.volume.GetMasterVolume()
                    plan.append((session.volume, now, target.level))
            fade_volumes(plan, self._settings.fade_ms)
        except Exception:
            logger.warning("fading music back failed; setting volume directly", exc_info=True)

    def _put_back(self, entries: dict[str, SavedVolume]) -> list[str]:
        """List again and set every stream still ducking's, after a first round of sets.

        Streams may have opened (at a part-faded level) or closed meanwhile.

        Returns:
            The apps that are done: still there, and every set worked. Only
            their entries may be dropped.
        """
        listed = self._find_sessions_by_app()
        done = []
        for app_id, saved in entries.items():
            sessions = listed.get(app_id, [])
            left = [s for s in sessions if is_left_ducked(s, saved)]
            if restore_volumes(left, saved) and sessions:
                done.append(app_id)
        return done

    def _save_state(self) -> None:
        entries = {**self._leftovers, **self._captured}
        if entries:
            save_volumes(self._state_path, entries)
        else:
            delete_saved_volumes(self._state_path)

    def _log_no_sessions_once(self) -> None:
        if self._has_logged_no_sessions:
            return
        targets = ", ".join(self._settings.processes)
        logger.info("no audio session found for %s; music ducking skipped", targets)
        self._has_logged_no_sessions = True


def _run_with_com(
    action: Callable[[], None], failure_message: str, log: Callable[..., None] = logger.warning
) -> bool:
    """Run `action` with COM initialised. Returns False (after logging) if anything failed.

    Broad on purpose: whatever goes wrong (COM error, process exiting
    mid-fade, a bug), speech must go on and the failure is logged.
    """
    try:
        with com_initialized():
            # The action runs, and any failure is logged, in a helper frame
            # inside this block. That way the traceback, which holds COM
            # pointers, is freed before CoUninitialize runs.
            return _run_logged(action, failure_message, log)
    except OSError:
        log("%s (COM could not be initialised)", failure_message, exc_info=True)
        return False


def _run_logged(action: Callable[[], None], failure_message: str, log: Callable[..., None]) -> bool:
    try:
        action()
    except Exception:
        log(failure_message, exc_info=True)
        return False
    return True
