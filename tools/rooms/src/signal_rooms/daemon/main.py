"""run_daemon: the rooms daemon's life, from taking the lock to cleaning up.

Order: logging, the one-daemon lock, load the identity, find the sidecar, build the route table,
start the supervisor thread and the workers, serve the loopback API with two tokens (CLI and
console), write daemon.json (only once the port listens), then wait for the stop event or a
signal. The identity key is loaded here and nowhere else at runtime.
"""

import asyncio
import base64
import logging
import os
import secrets
import signal
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from signal_rooms.daemon.api import Tokens, start_server
from signal_rooms.daemon.api.route_table import (
    RouteTableError,
    build_route_table,
    discover_route_modules,
)
from signal_rooms.daemon.api.route_types import Route
from signal_rooms.daemon.api.signing_gate import is_test_signing_on
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.lock import LockTimeoutError, file_lock
from signal_rooms.daemon.service import RoomsService
from signal_rooms.daemon.state_file import DaemonState, remove_state, write_state
from signal_rooms.daemon.worker_runner import (
    discover_worker_modules,
    join_workers,
    start_workers,
)
from signal_rooms.hello import build_hello
from signal_rooms.identity import IdentityError, LoadedIdentity, load_identity, load_profile
from signal_rooms.paths import find_sidecar
from signal_rooms.relays import load_relays
from signal_rooms.secrets import SecretStoreError
from signal_rooms.sidecar import SidecarSupervisor

EXIT_OK = 0
EXIT_ALREADY_RUNNING = 1
EXIT_NO_IDENTITY = 2
EXIT_NO_SIDECAR = 3
EXIT_BAD_ROUTES = 4

LOCK_FILE_NAME = "daemon.lock"
LOG_FILE_NAME = "daemon.log"
LOCK_WAIT_S = 2.0
TOKEN_BYTES = 32
STOP_POLL_S = 0.2
SUPERVISOR_JOIN_S = 30.0
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_BACKUPS = 3
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

logger = logging.getLogger(__name__)


def run_daemon(
    state_dir: Path, relay_only: bool = False, stop: threading.Event | None = None
) -> int:
    """Run the daemon until `stop` is set (or SIGINT/SIGTERM on the main thread).

    Args:
        state_dir: The state folder.
        relay_only: Diagnostic: tell the sidecar to use relay paths only.
        stop: Set it to shut down; one is made if not given.

    Returns:
        An exit code: 0, or EXIT_ALREADY_RUNNING / EXIT_NO_IDENTITY / EXIT_NO_SIDECAR /
        EXIT_BAD_ROUTES.
    """
    stop = stop or threading.Event()
    handlers = _add_log_handlers(state_dir)
    try:
        with file_lock(state_dir / LOCK_FILE_NAME, LOCK_WAIT_S):
            return _serve(state_dir, relay_only, stop)
    except LockTimeoutError:
        logger.error("another rooms daemon already runs on %s", state_dir)
        return EXIT_ALREADY_RUNNING
    finally:
        for handler in handlers:
            logging.getLogger("signal_rooms").removeHandler(handler)
            handler.close()


def _serve(state_dir: Path, relay_only: bool, stop: threading.Event) -> int:
    try:
        identity = load_identity(state_dir)
    except (IdentityError, SecretStoreError) as error:
        logger.error("can't load the identity: %s", error)
        return EXIT_NO_IDENTITY
    binary = find_sidecar()
    if binary is None:
        logger.error("the sidecar binary isn't installed (see tools/rooms/README.md)")
        return EXIT_NO_SIDECAR
    supervisor = SidecarSupervisor(
        binary,
        state_dir,
        lambda: _start_body(identity, state_dir, relay_only),
        identity.endpoint_id,
    )
    service = RoomsService(
        identity,
        state_dir,
        supervisor.link,
        lambda: {"restarts": supervisor.restarts, "relay_only": relay_only},
        supervisor.restart,
    )
    test_signing = is_test_signing_on(state_dir)
    if test_signing:
        logger.warning("TEST SIGNING is on: the CLI token may call console-only routes")
    context = DaemonContext(identity, state_dir, service, supervisor.link, test_signing)
    try:
        table = build_route_table(discover_route_modules())
    except (RouteTableError, ImportError) as error:
        logger.error("can't start: %s", error)
        return EXIT_BAD_ROUTES
    thread = threading.Thread(target=supervisor.run, args=(stop,), name="sidecar", daemon=True)
    thread.start()
    workers = []
    try:
        try:
            workers = start_workers(discover_worker_modules(), context, stop)
        except (RuntimeError, ImportError) as error:
            logger.error("can't start: %s", error)
            return EXIT_BAD_ROUTES
        asyncio.run(_serve_api(context, table, stop))
    finally:
        stop.set()
        join_workers(workers)
        thread.join(SUPERVISOR_JOIN_S)
    return EXIT_OK


def _start_body(identity: LoadedIdentity, state_dir: Path, relay_only: bool) -> dict:
    """The sidecar's /v1/start body, built fresh so a reload re-signs the current profile."""
    hello = build_hello(identity, load_profile(state_dir))
    return {
        "endpoint_secret_key": identity.endpoint_seed().hex(),
        "relays": load_relays(state_dir).to_json(),
        "relay_only": relay_only,
        "hello": base64.b64encode(hello).decode("ascii"),
    }


async def _serve_api(
    context: DaemonContext, table: dict[str, Route], stop: threading.Event
) -> None:
    tokens = Tokens(secrets.token_hex(TOKEN_BYTES), secrets.token_hex(TOKEN_BYTES))
    server = await start_server(context, tokens, table)
    try:
        state = DaemonState(server.port, tokens.cli, tokens.console, os.getpid())
        write_state(context.state_dir, state)
        logger.info("rooms daemon listening on 127.0.0.1:%s", server.port)
        received = _stop_on_signals()
        while not (stop.is_set() or received):
            await asyncio.sleep(STOP_POLL_S)
        stop.set()  # the workers wind down while the API closes
    finally:
        remove_state(context.state_dir, tokens.cli)
        await server.close()


def _stop_on_signals() -> list[int]:
    """Catch SIGINT/SIGTERM; the returned list fills as they arrive.

    The handler must not take a lock, so no `Event.set` in it: a second signal can interrupt the
    first one's handler (under systemd, `uv run` forwards the SIGTERM the daemon also got
    directly) and would wait for that lock forever. Signal handlers only exist on the main thread.
    """
    received: list[int] = []
    if threading.current_thread() is threading.main_thread():
        for name in ("SIGINT", "SIGTERM"):
            signal.signal(getattr(signal, name), lambda number, _frame: received.append(number))
    return received


def _add_log_handlers(state_dir: Path) -> list[logging.Handler]:
    """Log to daemon.log, and to stderr when there is one (pythonw has none)."""
    state_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            state_dir / LOG_FILE_NAME,
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUPS,
            encoding="utf-8",
        )
    ]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler(sys.stderr))
    root = logging.getLogger("signal_rooms")
    root.setLevel(logging.INFO)
    for handler in handlers:
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        root.addHandler(handler)
    return handlers
