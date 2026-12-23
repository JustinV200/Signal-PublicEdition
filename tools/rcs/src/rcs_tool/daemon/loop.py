"""run_daemon: the always-on loop behind `rcs daemon` (a logon task once the owner has paired).

Every poll interval a DaemonLoop round beats the heartbeat, keeps
`gmcli sync --follow` running (only while paired), has the watcher log new
texts to the brief, and has the OwnerDispatcher answer the owner commands it
queued: an exact fast command runs its tool CLI (rcs_tool.fast), and `stop`,
`new` and anything else go to main through the sessions daemon
(rcs_tool.main_link; both swappable, so tests pass fakes). Answers rcs posts
itself go out through OwnerReplier without blocking the loop; main answers a
text by its own rcs_notify. It also flushes
`rcs notify`'s merge buffer once its window closes. A round that posted
restarts sync, because the send's separate gmcli process leaves the store
reading "disconnected" (P2-T0). So does a ledger that changed since the last
round with no send still pending: a notify sent by another process (an MCP
server, the CLI). As a last resort, a health check that reads disconnected
while sync has run a while restarts it too (a send outside rcs).
Every HEALTH_CHECK_INTERVAL_S it runs `gmcli doctor` and
updates the health alerts; ENGINE_BROKEN_AFTER_CHECKS doctor failures in a row
(missing or mismatched gmcli, timeouts, bad output, any failure) raise the
engine alert, since sync
can't start without a verdict. daemon.lock is held for the daemon's lifetime,
so a second daemon refuses to start. Logs go to .state/daemon.log and never
carry message text.
"""

import logging
import subprocess
import time
from collections.abc import Callable
from contextlib import ExitStack
from datetime import datetime
from functools import partial
from logging.handlers import RotatingFileHandler

from signal_brief import BriefPaths, local_now
from signal_jsonstate import StateFileError, state_lock

from rcs_tool.archive import ArchiveError, ArchiveReader
from rcs_tool.config import LOG_FORMAT, RcsConfig, StatePaths
from rcs_tool.daemon.child_guard import ChildGuard, make_child_guard
from rcs_tool.daemon.health import HealthAlerts, HealthSignals
from rcs_tool.daemon.owner_dispatch import MainApi, OwnerDispatcher
from rcs_tool.daemon.supervisor import SyncSupervisor
from rcs_tool.daemon.watcher import Watcher
from rcs_tool.engine import Engine, EngineError
from rcs_tool.fast import CliRunner, FastPath, run_tool_cli
from rcs_tool.main_link import build_main_link
from rcs_tool.notify import Notifier
from rcs_tool.owner import OwnerReplier, ledger_signature, ledger_view, load_channel_id
from rcs_tool.service import Health, check_health, write_heartbeat

log = logging.getLogger(__name__)

HEALTH_CHECK_INTERVAL_S = 60.0
ENGINE_BROKEN_AFTER_CHECKS = 3
LOG_MAX_BYTES = 1_000_000
LOG_BACKUPS = 1


def run_daemon(config: RcsConfig, paths: StatePaths, brief_paths: BriefPaths) -> None:
    """Run until interrupted.

    Raises:
        DaemonAlreadyRunningError: Another daemon holds daemon.lock.
        StateFileError: daemon.lock can't be opened at all.
    """
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    _log_to_file(paths)
    _check_lock_file_opens(paths)
    with ExitStack() as held:
        try:
            held.enter_context(state_lock(paths.daemon_lock))
        except StateFileError as error:
            # The file opens (checked above), so the lock is held by another daemon.
            raise DaemonAlreadyRunningError from error
        main = build_main_link(config, paths)
        log.info("rcs daemon started; owner texts go to main")
        loop = DaemonLoop(config, paths, brief_paths, main, run_tool_cli)
        try:
            while True:
                loop.run_round(local_now(), time.monotonic())
                loop.wait_for_next_round(config.daemon.poll_interval_s)
        finally:
            loop.supervisor.stop()
            loop.close_owner()
            main.close()
            log.info("rcs daemon stopped")


class DaemonAlreadyRunningError(Exception):
    """Another rcs daemon holds daemon.lock."""


def _check_lock_file_opens(paths: StatePaths) -> None:
    """Tell an unopenable lock file apart from a held one (state_lock raises the same error)."""
    try:
        with paths.daemon_lock.open("a"):
            pass
    except OSError as error:
        raise StateFileError(f"can't open {paths.daemon_lock.name}: {error}") from error


class DaemonLoop:
    """One daemon's state between rounds: the supervisor, watcher, alerts and last verdict."""

    def __init__(
        self,
        config: RcsConfig,
        paths: StatePaths,
        brief_paths: BriefPaths,
        main: MainApi,
        run_cli: CliRunner,
    ) -> None:
        """Args: config: rcs.toml; paths: rcs's state; brief_paths: the brief's state;
        main: takes owner texts, `stop` and `new` (main_link.MainLink, or a test fake);
        run_cli: runs the fast path's tool CLIs (a fake in tests).

        Raises:
            ConfigError: A bad `owner.fast_aliases` entry."""
        self._paths = paths
        self._engine = Engine(config.engine, paths)
        start = partial(_start_sync, self._engine, paths, make_child_guard())
        self.supervisor = SyncSupervisor(start)
        self._watcher = Watcher(
            ArchiveReader(paths.database),
            paths,
            brief_paths,
            config.daemon.alert_max_age_h,
            config.owner,
        )
        self._dispatcher = OwnerDispatcher(
            self._watcher.owner_inbox,
            main,
            OwnerReplier(self._engine, paths, config.owner),
            FastPath(config.owner.fast_aliases, run_cli),
        )
        self._notifier = Notifier(self._engine, paths, brief_paths, config)
        self._owner_settings = config.owner
        self._poll_interval_s = config.daemon.poll_interval_s
        self._ledger_seen = _ledger_signature_or_none(paths)
        self._alerts = HealthAlerts(paths, brief_paths)
        self._health: Health | None = None
        self._failed_checks = 0
        self._next_health_check = 0.0

    def run_round(self, now: datetime, monotonic_now: float) -> None:
        """Heartbeat, health check when due, supervisor tick, watcher poll, owner replies,
        the notify flush, then a sync restart if anything was posted.

        Args:
            now: Aware local time (for files and the brief).
            monotonic_now: Monotonic seconds (for intervals and backoff).
        """
        _guard("heartbeat", partial(write_heartbeat, self._paths, now))
        if monotonic_now >= self._next_health_check:
            self._check_health(now, monotonic_now)
            self._next_health_check = monotonic_now + HEALTH_CHECK_INTERVAL_S
        health = self._health
        may_run = health is not None and health.paired and not health.needs_repair
        self.supervisor.tick(monotonic_now, may_run)
        if self._paths.session.exists():
            _guard("watcher", partial(self._watcher.poll, now))
        posted = self._answer_owner(now)
        posted |= self._flush_notify(now)
        if self._ledger_moved(now) or posted:
            self.supervisor.restart(monotonic_now, "after an owner-channel send")

    def close_owner(self) -> None:
        """Stop the owner dispatcher's fast worker (the daemon is stopping)."""
        self._dispatcher.close()

    def wait_for_next_round(self, poll_interval_s: float) -> None:
        """Sleep until the next round: the poll interval, or less when an owner answer is ready."""
        self._dispatcher.answer_ready.wait(poll_interval_s)
        self._dispatcher.answer_ready.clear()

    def _answer_owner(self, now: datetime) -> bool:
        """One dispatcher round; True if anything was posted."""
        try:
            return self._dispatcher.run(now)
        except StateFileError as error:
            log.warning("owner inbox failed: %s", error)
            return False

    def _flush_notify(self, now: datetime) -> bool:
        """Send the notify merge buffer when due; True if anything (maybe) went out."""
        try:
            return self._notifier.flush(now, early_s=self._poll_interval_s)
        except StateFileError as error:
            log.warning("notify flush failed: %s", error)
            return False

    def _ledger_moved(self, now: datetime) -> bool:
        """Whether the ledger changed since the last round and no send is pending.

        While another process's send waits for its echo, the change isn't taken
        yet, so sync isn't restarted under that send.
        """
        try:
            signature = ledger_signature(self._paths)
            if signature == self._ledger_seen:
                return False
            channel_id = load_channel_id(self._paths)
            if (
                channel_id is not None
                and ledger_view(self._paths, self._owner_settings, channel_id, now).pending_hashes
            ):
                return False
        except StateFileError as error:
            log.warning("ledger check failed: %s", error)
            return False
        self._ledger_seen = signature
        return True

    def _check_health(self, now: datetime, monotonic_now: float) -> None:
        """Run doctor (keeping the last verdict when it fails) and update the alerts."""
        try:
            self._health = check_health(self._engine, self._paths)
            self._failed_checks = 0
        except EngineError as error:
            self._failed_checks += 1
            log.warning("health check failed (%d in a row): %s", self._failed_checks, error)
        health = self._health
        if health is not None and health.disconnected:
            self.supervisor.restart_if_stale(monotonic_now)
        signals = HealthSignals(
            needs_repair=health is not None and health.needs_repair,
            phone_unreachable=health is not None and health.phone_unreachable,
            crash_looping=self.supervisor.is_crash_looping(monotonic_now),
            engine_broken=self._failed_checks >= ENGINE_BROKEN_AFTER_CHECKS,
        )
        _guard("health alerts", partial(self._alerts.update, signals, now))


def _ledger_signature_or_none(paths: StatePaths) -> tuple[int, int] | None:
    """The ledger's signature at start; an unreadable one is logged and taken as none."""
    try:
        return ledger_signature(paths)
    except StateFileError as error:
        log.warning("ledger check failed: %s", error)
        return None


def _guard(step: str, action: Callable[[], object]) -> None:
    """Run one loop step; log its expected failures so the loop keeps going."""
    try:
        action()
    except (ArchiveError, StateFileError) as error:
        log.warning("%s failed: %s", step, error)


def _start_sync(engine: Engine, paths: StatePaths, guard: ChildGuard) -> subprocess.Popen:
    """Start sync with its output in the owner-only store, replacing the last run's log.

    `guard` ties the child to this process, so it dies even when the daemon is killed.
    """
    paths.store.mkdir(parents=True, exist_ok=True)
    with paths.sync_log.open("wb") as log_file:
        # Popen duplicates the handle, so closing ours leaves the child's open.
        child = engine.start_sync(log_file, guard.popen_kwargs())
    guard.adopt(child)
    return child


def _log_to_file(paths: StatePaths) -> None:
    handler = RotatingFileHandler(
        paths.daemon_log, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
