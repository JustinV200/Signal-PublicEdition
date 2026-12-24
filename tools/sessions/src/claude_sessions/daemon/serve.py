"""serve: runs the sessions daemon until Ctrl+C or a shutdown request.

Wires the real collaborators (SDK client, approval router, voice-hub
notifier, transcript lookup, agents.json store, event bus) into a
SessionManager, starts the background services and serves it over IPC. The
approval router (approvals.ApprovalRouter) sends each call to the console
cards or the desktop dialog, or allows it under local full auto, and the
approvals ops act on it. The question router (daemon.questions) sends agents'
questions the same two ways, sharing its viewer presence, but never full
auto. Agents' waits (daemon.waits) are kept in `.state/waits.json`. The
port is bound before an old sessions.json is migrated and agents.json loaded,
and a fresh token is written only after that. On the way out every live
session is stopped before the port is released. A
kill-on-close job object covers a hard crash, so no CLI process outlives the
daemon either way.
"""

import asyncio
import logging
import os
import shutil
import signal
import sys
import time
from typing import Any

from signal_hub_notify import Notifier

from claude_sessions.agents import AgentAdapter, RoutingAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.agents.stub import StubAdapter, stub_delay_s, stub_requested
from claude_sessions.approvals import (
    ApprovalRouter,
    Approver,
    ConsoleApprover,
    DialogApprover,
    FullAutoLog,
    FullAutoSwitch,
    RoomCallLog,
    ViewerPresence,
)
from claude_sessions.config import (
    Settings,
    agents_file,
    daemon_token_file,
    full_auto_file,
    private_file,
    read_only_file,
    sessions_file,
    throttled_mode_file,
)
from claude_sessions.daemon.background import start_services, stop_services
from claude_sessions.daemon.deps import ManagerDeps
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.job_object import kill_children_with_daemon
from claude_sessions.daemon.lifecycle import kill_leftover_agents, return_waiting
from claude_sessions.daemon.manager import SessionManager
from claude_sessions.daemon.owner_start import OwnerStarts
from claude_sessions.daemon.questions import DialogAsker, PendingQuestions, QuestionRouter
from claude_sessions.daemon.server import DaemonServer, ListenSpec
from claude_sessions.daemon.session import SessionStore, migrate_sessions_file
from claude_sessions.daemon.throttled_mode import ThrottledMode
from claude_sessions.daemon.waits import SchedulerLink, WaitRegistry
from claude_sessions.models import Source
from claude_sessions.read_only import ListedCommands
from claude_sessions.repos import find_transcript_cwd

logger = logging.getLogger(__name__)


async def serve(
    settings: Settings,
    approver: Approver | None = None,
    adapter: AgentAdapter | None = None,
) -> None:
    """Serve until a shutdown request arrives or the task is cancelled.

    Args:
        settings: Ports, state folder and approval timeout.
        approver: Decides tool calls; default the ApprovalRouter (tests may
            pass a fake; the approvals ops still act on the router).
        adapter: Opens agent sessions; default the real ClaudeAdapter (tests pass a fake).

    Raises:
        OSError: The daemon port is already in use, or the token can't be written.
    """
    kill_children_with_daemon()
    notifier = Notifier(settings.hub_host, settings.hub_port, settings.hub_token_file)
    bus = EventBus()
    approvals = build_approval_router(settings, bus)
    questions = QuestionRouter(
        pending=PendingQuestions(bus.publish, settings.question_timeout_s),
        dialog=DialogAsker(),
        presence=approvals.presence,
    )
    deps = ManagerDeps(
        store=SessionStore(agents_file(settings.state_dir), private_file(settings.state_dir)),
        adapter=adapter or choose_adapter(settings),
        approver=approver or approvals,
        notifier=notifier,
        find_transcript_cwd=find_transcript_cwd,
        clock=time.time,
        repo_roots=settings.repo_roots,
        bus=bus,
        questions=questions,
        waits=WaitRegistry(settings.state_dir, SchedulerLink()),
        owner_starts=OwnerStarts(),
        throttled_mode=ThrottledMode(throttled_mode_file(settings.state_dir)),
        listed_commands=ListedCommands(read_only_file(settings.state_dir)),
    )
    manager = SessionManager(deps)
    shutdown_requested = asyncio.Event()
    if os.name != "nt":
        # SIGTERM (systemd stop, kill) asks for the same clean shutdown as the IPC request.
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, shutdown_requested.set)
    token_file = daemon_token_file(settings.state_dir, settings.daemon_port)
    listen = ListenSpec(settings.daemon_host, settings.daemon_port, token_file)
    server = DaemonServer(manager, listen, shutdown_requested.set, approvals)
    # Port first: a rival daemon that can't bind stops here, before touching the agents files.
    await server.bind()
    services: list[asyncio.Task[Any]] = []
    try:
        migrate_sessions_file(agents_file(settings.state_dir), sessions_file(settings.state_dir))
        manager.load()
        await kill_leftover_agents(manager.all_sessions())
        services = start_services(deps.bus, manager)
        # Before anyone can call: a resume of one of them would drop its saved prompts.
        return_waiting(manager)
        # Publishes the token, then accepts connections.
        await server.start()
        await shutdown_requested.wait()
        logger.info("Shutdown requested")
    finally:
        # Stop sessions while still holding the port, so a successor daemon can't
        # load agents.json before these last saves land.
        # Before stop_all: an allowed manager still being created is stopped with the rest.
        await deps.owner_starts.close()
        await manager.stop_all()
        await stop_services(services)
        await server.close()
        # The last full-auto calls' brief entries.
        await approvals.full_auto_log.drain()
        await notifier.drain()
        logger.info("Sessions daemon stopped")


def choose_adapter(settings: Settings) -> AgentAdapter:
    """The stub agent when SIGNAL_SESSIONS_STUB_AGENT=1 on an isolated state folder, else the
    router over the installed sources: Claude, and on Linux local models when OpenCode is
    installed and Codex when it is.

    Raises:
        StubRefusedError: The stub was asked for on the real state folder.
    """
    if stub_requested(os.environ, settings.state_dir, settings.daemon_port):
        return StubAdapter(stub_delay_s(os.environ))
    adapters: dict[Source, AgentAdapter] = {Source.CLAUDE: ClaudeAdapter()}
    if sys.platform == "linux" and (opencode := shutil.which("opencode")):
        # Here, not at the top: agents.acp imports from the daemon package, which loads this.
        from claude_sessions.agents.acp import AcpAdapter
        from claude_sessions.agents.acp.opencode import OpenCodeProfile

        adapters[Source.LOCAL] = AcpAdapter(OpenCodeProfile(settings.state_dir, opencode))
    if sys.platform == "linux" and (codex := shutil.which("codex")):
        # Here, not at the top: agents.codex imports from the daemon package, which loads this.
        from claude_sessions.agents.codex import CodexAdapter, CodexDeps

        adapters[Source.CODEX] = CodexAdapter(settings.state_dir, CodexDeps(codex=(codex,)))
    return RoutingAdapter(adapters)


def build_approval_router(settings: Settings, bus: EventBus) -> ApprovalRouter:
    """The daemon's real approval router (spec 7.4, plan D8 and D10).

    Args:
        settings: The approval timeout and the state folder (for full-auto.json).
        bus: Where approval events are published.

    Returns:
        A router with the console cards, the desktop dialog, viewer presence,
        the saved full-auto switch and the brief log.
    """
    timeout_s = settings.approval_timeout_s
    full_auto_log = FullAutoLog()
    return ApprovalRouter(
        console=ConsoleApprover(bus.publish, timeout_s),
        dialog=DialogApprover(timeout_s),
        presence=ViewerPresence(),
        full_auto=FullAutoSwitch(full_auto_file(settings.state_dir)),
        full_auto_log=full_auto_log,
        call_log=RoomCallLog(settings.state_dir, full_auto_log),
    )
