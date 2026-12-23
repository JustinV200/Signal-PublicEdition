"""Pairing and phone health from `gmcli doctor`, and the status report rcs_status returns.

doctor is offline: it reads the session and the health evidence `sync --follow`
records in the store (internal/store/health.go). An expired pairing sets
invalidation "auth_invalid"; an unreachable phone sets phone "unresponsive" or
transport "interrupted". T0 (2026-11-16) found these values in the pinned
binary but couldn't trigger them live. While sync isn't running, doctor shows
phone "unknown", transport and invalidation "disconnected"; that's neither.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from rcs_tool.config import StatePaths
from rcs_tool.engine import MESSAGES, Engine, EngineError, EngineErrorKind, parse_doctor
from rcs_tool.service.heartbeat import daemon_running
from rcs_tool.views import time_text

AUTH_INVALID = "auth_invalid"
PHONE_UNRESPONSIVE = "unresponsive"
TRANSPORT_INTERRUPTED = "interrupted"
TRANSPORT_DISCONNECTED = "disconnected"
UNKNOWN_PHONE = "unknown"
DAEMON_DOWN = "The rcs daemon isn't running, so new texts aren't syncing or reaching the brief."
ALL_GOOD = "Paired and syncing."


@dataclass(frozen=True)
class Health:
    """What doctor says about the pairing and the phone.

    Attributes:
        paired: A paired session exists.
        needs_repair: A session exists but isn't usable (expired or logged out).
        phone_unreachable: The last sync saw the phone or the relay stop answering.
        phone: doctor's phone state ("responding", "unresponsive", or "unknown" while
            sync isn't running).
        last_sync_ms: When sync last got data from the phone or relay
            (health.data_evidence_ms), or None.
        disconnected: The store says the connection is closed (transport
            "disconnected"). Normal while sync isn't running; while it is, another
            gmcli process (a send) has overwritten its state on exit (P2-T0).
    """

    paired: bool
    needs_repair: bool
    phone_unreachable: bool
    phone: str
    last_sync_ms: int | None
    disconnected: bool = False


def check_health(engine: Engine, paths: StatePaths) -> Health:
    """Run doctor (or skip it when there's no session yet).

    Raises:
        EngineError: doctor couldn't run or printed no valid report.
    """
    if not paths.session.exists():
        return Health(False, False, False, UNKNOWN_PHONE, None)
    report = parse_doctor(engine.run_json(["doctor"], json_on_failure=True))
    needs_repair = not report.paired or report.invalidation == AUTH_INVALID
    unreachable = report.phone == PHONE_UNRESPONSIVE or report.transport == TRANSPORT_INTERRUPTED
    disconnected = report.transport == TRANSPORT_DISCONNECTED
    return Health(
        report.paired, needs_repair, unreachable, report.phone, report.last_sync_ms, disconnected
    )


def status_report(engine: Engine, paths: StatePaths, poll_interval_s: float, now: datetime) -> dict:
    """The rcs_status result: paired, phone, last sync, daemon running, and a hint.

    Args:
        engine: Runs doctor.
        paths: The state files.
        poll_interval_s: The daemon's loop interval, to judge its heartbeat.
        now: Aware current time.

    Returns:
        A JSON-ready dict. An engine failure is reported in it, never raised.
    """
    running = daemon_running(paths, now, poll_interval_s)
    try:
        health = check_health(engine, paths)
    except EngineError as error:
        return {"paired": None, "daemon_running": running, "message": str(error)}
    report: dict[str, Any] = {
        "paired": health.paired and not health.needs_repair,
        "phone": health.phone,
        "last_sync": time_text(health.last_sync_ms) if health.last_sync_ms else None,
        "daemon_running": running,
    }
    report["message"] = _hint(paths, health, running)
    return report


def _hint(paths: StatePaths, health: Health, running: bool) -> str:
    if not paths.session.exists():
        return MESSAGES[EngineErrorKind.NOT_PAIRED]
    if health.needs_repair:
        return MESSAGES[EngineErrorKind.NEEDS_REPAIR]
    if health.phone_unreachable:
        return MESSAGES[EngineErrorKind.PHONE_OFFLINE]
    return ALL_GOOD if running else DAEMON_DOWN
