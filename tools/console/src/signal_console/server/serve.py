"""Run the console server in the foreground (`console serve`) until it's stopped.

It binds 127.0.0.1:<port>, then writes .state/local-key and .state/daemon.json
(so a server that fails to bind never clobbers a running one's files), and
polls status and the task list until cancelled (and, in the public edition,
checks for updates every 6 hours). On a clean exit it removes daemon.json if that
still names this process.
"""

import asyncio
import logging
import os
import time
from pathlib import Path

import aiohttp
import psutil
from aiohttp import web
from signal_brief import BriefPaths

from signal_console.health import HealthPaths
from signal_console.models import ModelFiles
from signal_console.paths import (
    DAEMON_FILE,
    HISTORY_FILE,
    LOCAL_KEY_FILE,
    LOOPBACK_HOST,
    REPO_ROOT,
    SESSION_DIGESTS_FILE,
    TASKS_FILE,
    USAGE_FILE_PATH,
    WHITEBOARD_STATE_DIR,
)
from signal_console.server.action_runner import ActionRunner
from signal_console.server.app import build_app
from signal_console.server.dispatch import Dispatcher
from signal_console.server.events import EventHub
from signal_console.server.security import SessionAuth
from signal_console.server.services import Services
from signal_console.server.tasks_feed import TasksFeed
from signal_console.server.watcher import StatusWatcher
from signal_console.setup_cli import SetupRunner, default_prefix
from signal_console.state_files import (
    ensure_state_dir,
    new_secret,
    read_json,
    write_json,
    write_secret,
)
from signal_console.status import DeviceReader
from signal_console.updates import (
    UPDATE_FILE,
    ConsoleRestarter,
    UpdateService,
    real_post_tools,
    run_update_checks,
)

SHUTDOWN_TIMEOUT_S = 2.0

log = logging.getLogger(__name__)


async def serve(port: int, state_dir: Path, web_dir: Path) -> None:
    """Serve the console until cancelled (Ctrl+C or the process being stopped).

    Args:
        port: The loopback port to listen on.
        state_dir: The console's .state folder.
        web_dir: The built frontend folder.

    Raises:
        OSError: The port couldn't be bound (another console server is probably running).
    """
    ensure_state_dir(state_dir)
    local_key = new_secret()
    events = EventHub(state_dir / HISTORY_FILE)
    async with aiohttp.ClientSession() as session:
        model_files = ModelFiles.for_repo(state_dir)
        brief_paths = BriefPaths()
        status = StatusWatcher(
            events, state_dir, session, model_files=model_files, brief_paths=brief_paths
        )
        dispatcher = Dispatcher(events, state_dir)
        tasks = TasksFeed(events, state_dir / TASKS_FILE, USAGE_FILE_PATH)
        services = Services(
            events,
            # Built (and its saved sessions loaded) before the port opens, so a page
            # from before a restart is never refused while this server starts.
            SessionAuth(state_dir / SESSION_DIGESTS_FILE),
            status,
            dispatcher,
            ActionRunner(events, state_dir, status),
            local_key,
            tasks,
            DeviceReader(session),
            session,
            WHITEBOARD_STATE_DIR,
            brief_paths,
            model_files,
            SetupRunner(default_prefix(REPO_ROOT), REPO_ROOT),
            HealthPaths(state_dir=state_dir, web_dist_dir=web_dir),
            _update_service(port, state_dir),
        )
        runner = web.AppRunner(
            build_app(services, web_dir), access_log=None, shutdown_timeout=SHUTDOWN_TIMEOUT_S
        )
        await runner.setup()
        try:
            await web.TCPSite(runner, LOOPBACK_HOST, port).start()
            # The key goes in before daemon.json, so a caller that finds the port finds the key.
            write_secret(state_dir / LOCAL_KEY_FILE, local_key)
            daemon = {
                "pid": os.getpid(),
                # Lets callers tell this server from a stale record (local_api.server_port).
                "createTime": psutil.Process().create_time(),
                "port": port,
                "startedAt": time.time(),
            }
            write_json(state_dir / DAEMON_FILE, daemon)
            log.info("Signal console on http://%s:%d/", LOOPBACK_HOST, port)
            # The update timer returns at once outside the public edition.
            await asyncio.gather(status.run(), tasks.run(), run_update_checks(services.updates))
        finally:
            _forget_daemon(state_dir)
            await runner.cleanup()


def _update_service(port: int, state_dir: Path) -> UpdateService:
    # The post-steps ask the restarter; it starts once the update's reply has ended.
    restarter = ConsoleRestarter(port, state_dir, asyncio.get_running_loop())
    post_tools = real_post_tools(REPO_ROOT, state_dir, restarter)
    return UpdateService(
        REPO_ROOT, state_dir / UPDATE_FILE, post_tools, on_stream_end=restarter.start_pending
    )


def _forget_daemon(state_dir: Path) -> None:
    daemon = read_json(state_dir / DAEMON_FILE)
    if daemon is not None and daemon.get("pid") == os.getpid():
        (state_dir / DAEMON_FILE).unlink(missing_ok=True)
