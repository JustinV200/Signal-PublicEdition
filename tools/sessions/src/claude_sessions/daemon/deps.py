"""ManagerDeps: what the SessionManager is built from; kept apart so manager.py is about sessions.

serve() fills it with the real collaborators; tests pass fakes.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from signal_hub_notify import Notifier

from claude_sessions.agents import AgentAdapter
from claude_sessions.approvals import Approver
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.owner_start import OwnerStarts
from claude_sessions.daemon.questions import QuestionRouter
from claude_sessions.daemon.session import SessionStore
from claude_sessions.daemon.throttled_mode import ThrottledMode
from claude_sessions.daemon.waits import WaitRegistry
from claude_sessions.read_only import ListedCommands

# Finds the folder an existing Claude session ran in (repos.find_transcript_cwd).
FindTranscriptCwd = Callable[[str], Path | None]


@dataclass(frozen=True)
class ManagerDeps:
    """The manager's collaborators; tests pass fakes for all but the store and bus.

    Attributes:
        store: Persists records.
        adapter: Opens agent sessions.
        approver: Decides tool calls.
        notifier: Sends voice notifications.
        find_transcript_cwd: Looks up where an unmanaged Claude session ran.
        clock: Seconds since the epoch.
        repo_roots: Sessions may only run in folders inside these.
        bus: Every session publishes its events here; subscribe reads them.
        questions: Routes agents' questions (the answer_question op acts on it);
            None in a daemon built without it (tests), where every question is skipped.
        waits: Agents' waits on the scheduler (the waits ops act on it); None in a daemon
            built without it (tests), where the waits ops refuse.
        owner_starts: The owner_start requests and their confirm window; None in a daemon
            built without it, where the owner ops refuse.
        throttled_mode: Lets fewer agents work at once (the throttled_mode op sets it).
        listed_commands: The owner's read-only commands, which run without asking.
    """

    store: SessionStore
    adapter: AgentAdapter
    approver: Approver
    notifier: Notifier
    find_transcript_cwd: FindTranscriptCwd
    clock: Callable[[], float]
    repo_roots: tuple[Path, ...]
    bus: EventBus
    questions: QuestionRouter | None = None
    waits: WaitRegistry | None = None
    owner_starts: OwnerStarts | None = None
    throttled_mode: ThrottledMode = field(default_factory=ThrottledMode)
    listed_commands: ListedCommands = field(default_factory=ListedCommands)
