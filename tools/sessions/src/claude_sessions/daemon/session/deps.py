"""SessionDeps: what every ManagedSession shares, supplied by the SessionManager."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from signal_hub_notify import Notifier

from claude_sessions.agents import AgentAdapter, require_capabilities
from claude_sessions.approvals import Approver
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.questions import QuestionRouter
from claude_sessions.daemon.throttled_mode import ThrottledMode
from claude_sessions.daemon.usage_report import UsageReporter


@dataclass(frozen=True)
class SessionDeps:
    """What every managed session shares, supplied by the SessionManager.

    Attributes:
        adapter: Opens agent sessions (ClaudeAdapter; tests may pass a fake).
            It must have every required capability.
        approver: Decides tool calls the CLI would prompt for.
        notifier: Sends voice notifications to the hub.
        on_change: Called after the record changes, to persist it.
        clock: Returns the time in seconds since the epoch.
        bus: Where the session's events are published (a private one when not given).
        can_control: False when the agent can't compact or clear (an adopted session
            still open in VS Code or a terminal), so those are refused up front.
        questions: Routes the agent's questions to the owner; None skips them all.
        usage_reporter: Sends plan usage and turn cost to the usage tool; None reports nothing.
        throttled_mode: Lets fewer agents work at once (a private one, off, when not given).
        private_root: Where private agents' data folders go; None runs no private agent.
    """

    adapter: AgentAdapter
    approver: Approver
    notifier: Notifier
    on_change: Callable[[], None]
    clock: Callable[[], float]
    bus: EventBus = field(default_factory=EventBus)
    can_control: bool = True
    questions: QuestionRouter | None = None
    usage_reporter: UsageReporter | None = None
    throttled_mode: ThrottledMode = field(default_factory=ThrottledMode)
    private_root: Path | None = None

    def __post_init__(self) -> None:
        """Refuse an adapter missing part of the minimum, so the daemon fails at start.

        Raises:
            AdapterRefusedError: The adapter lacks a required capability.
        """
        require_capabilities(self.adapter.name, self.adapter.capabilities)
