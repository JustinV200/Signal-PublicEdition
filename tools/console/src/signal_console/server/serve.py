"""Run the console server in the foreground (`console serve`) until it's stopped.

It binds 127.0.0.1:<port>, then writes .state/local-key and .state/daemon.json
(so a server that fails to bind never clobbers a running one's files), and
polls status and the task list, follows the sessions daemon's agent events
(agents/bridge) and the rooms daemon's events (rooms/bridge) and runs the usage
poller (`usage_poll`, every 5 minutes) until cancelled (and, in the public edition,
checks for updates every 6 hours). Once its own port is open it opens the phone
door too, but only when .state/remote.json is valid (server/remote).
On a clean exit it removes daemon.json if that still names this process.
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
from signal_confirm import confirm_async

from signal_console.agents import DaemonClient, MainChat
from signal_console.agents.bridge import AgentBridge, ViewerPresence
from signal_console.appearance import APPEARANCE_FILE
from signal_console.desktop import DesktopKey
from signal_console.health import HealthPaths
from signal_console.models import ModelFiles
from signal_console.paths import (
    DAEMON_FILE,
    HISTORY_FILE,
    LOCAL_KEY_FILE,
    LOOPBACK_HOST,
    REMOTE_CONFIG_FILE,
    REPO_ROOT,
    SESSION_DIGESTS_FILE,
    TASKS_FILE,
    USAGE_FILE_PATH,
    WHITEBOARD_STATE_DIR,
)
from signal_console.rooms import make_rooms_service, rooms_state_dir
from signal_console.rooms.bridge import CURSOR_FILE, RoomsBridge
from signal_console.server.action_runner import ActionRunner
from signal_console.server.agent_tasks import AgentTasksMirror
from signal_console.server.app import build_app
from signal_console.server.dispatch import Dispatcher
from signal_console.server.events import EventHub
from signal_console.server.remote import PhoneAccess, PhoneDoor
from signal_console.server.security import SessionAuth
from signal_console.server.services import Services
from signal_console.server.tasks_feed import TasksFeed
from signal_console.server.tool_pages import (
    ACTIVITY_DIR,
    ActivityLog,
    ActivityRecorder,
    ToolActivity,
    load_registry,
    providers,
    servers_to_tools,
)
from signal_console.server.tool_pages.hardware import HardwareActivity
from signal_console.server.watcher import StatusWatcher
from signal_console.setup_cli import SetupRunner, default_prefix
from signal_console.setup_snapshot import SNAPSHOT_FILE, run_refresher, status_cache_for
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
from signal_console.usage_poll import run_usage_poller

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
    daemon_client = DaemonClient()
    providers()  # a tool page provider that breaks the rules stops the start, not a request
    events, dispatcher, bridge = _agent_parts(daemon_client, state_dir)
    _record_tool_activity(events, state_dir)
    async with aiohttp.ClientSession() as session:
        model_files = ModelFiles.for_repo(state_dir)
        brief_paths = BriefPaths()
        status = StatusWatcher(
            events, state_dir, session, model_files=model_files, brief_paths=brief_paths
        )
        tasks = TasksFeed(events, state_dir / TASKS_FILE, USAGE_FILE_PATH)
        agent_tasks = AgentTasksMirror(daemon_client, state_dir / TASKS_FILE)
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
            daemon_client,
            bridge,
            state_dir / APPEARANCE_FILE,
            make_rooms_service(
                session, rooms_state_dir(), state_dir, events.publish, confirm=confirm_async
            ),
            DesktopKey(state_dir),
            state_dir,
        )
        # Shut until remote.json says otherwise (opened below, once the local port is ours).
        phone_door = PhoneDoor(
            services, PhoneAccess(events, state_dir), web_dir, state_dir / REMOTE_CONFIG_FILE
        )
        runner = web.AppRunner(
            build_app(services, web_dir, phone_door),
            access_log=None,
            shutdown_timeout=SHUTDOWN_TIMEOUT_S,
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
            await phone_door.reload()  # stays shut without a valid .state/remote.json
            rooms_bridge = _rooms_bridge(services, state_dir)
            # The update timer returns at once outside the public edition.
            await asyncio.gather(
                status.run(),
                tasks.run(),
                agent_tasks.run(),
                run_update_checks(services.updates),
                bridge.run(),
                run_refresher(status_cache_for(services.setup), state_dir / SNAPSHOT_FILE),
                run_usage_poller(),
                rooms_bridge.run(),
            )
        finally:
            await status_cache_for(services.setup).aclose()
            _forget_daemon(state_dir)
            # The local app's shutdown ends every event stream, the phone's too.
            await runner.cleanup()
            await phone_door.close()


def _agent_parts(client: DaemonClient, state_dir: Path) -> tuple[EventHub, Dispatcher, AgentBridge]:
    """The feed, the chat dispatcher and the daemon stream bridge, wired to one daemon client.

    The feed reports its open stream count to the bridge's presence reporter (plan D8).
    """
    presence = ViewerPresence(lambda is_present: client.call("viewers", {"present": is_present}))
    events = EventHub(state_dir / HISTORY_FILE, presence.listeners_changed)
    dispatcher = Dispatcher(events, MainChat(client).send)
    return events, dispatcher, AgentBridge(client, events, dispatcher.fail_dropped, presence)


def _record_tool_activity(events: EventHub, state_dir: Path) -> None:
    """Have the tool pages' activity recorder watch the feed (the console starts without it
    when the tool registry can't be read)."""
    try:
        owners = servers_to_tools(load_registry())
    except (OSError, ValueError, KeyError):
        log.exception("couldn't read the tool registry: tool pages will record no activity")
        return
    activity_log = ActivityLog(state_dir / ACTIVITY_DIR)
    events.add_observer(ActivityRecorder(activity_log, owners).observe)
    events.add_observer(HardwareActivity(activity_log).observe)


def _rooms_bridge(services: Services, state_dir: Path) -> RoomsBridge:
    """The poller that carries the rooms daemon's events to the pages and the activity log."""
    activity = ToolActivity(ActivityLog(state_dir / ACTIVITY_DIR), "rooms")

    def has_viewers() -> bool:
        return services.events.listener_count > 0

    return RoomsBridge(services.rooms, has_viewers, activity.record_many, state_dir / CURSOR_FILE)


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
