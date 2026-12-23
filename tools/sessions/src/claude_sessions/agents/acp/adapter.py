"""AcpAdapter: an AgentAdapter for one ACP agent, described by a profile."""

from claude_sessions.agents.acp.connect import CONTROL_TIMEOUT_S
from claude_sessions.agents.acp.profile import AcpProfile
from claude_sessions.agents.acp.session import AcpSession
from claude_sessions.agents.adapter import CallLogger, LaunchSpec, QuestionAsker, ToolCallDecider
from claude_sessions.agents.capabilities import REQUIRED_CAPABILITIES
from claude_sessions.approvals import validate_permission_mode


class AcpAdapter:
    """Runs agents on the CLI `profile` describes; a local model costs no plan usage."""

    capabilities = REQUIRED_CAPABILITIES
    spends_usage = False

    def __init__(self, profile: AcpProfile, control_timeout_s: float = CONTROL_TIMEOUT_S) -> None:
        self.name = profile.name
        # The router runs an abliterated model only where the profile guards it.
        self.guards_abliterated = getattr(profile, "guards_abliterated", False)
        self._profile = profile
        self._timeout_s = control_timeout_s

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> AcpSession:
        """Prepare a session (see AgentAdapter.open)."""
        validate_permission_mode(spec.permission_mode)
        if (spec.session_id is None) == (spec.resume is None):
            raise ValueError("Set exactly one of session_id and resume.")
        return AcpSession(self._profile, spec, decide, ask, log_call, self._timeout_s)
