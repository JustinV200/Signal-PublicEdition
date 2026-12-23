"""RoutingAdapter: one AgentAdapter in front of one per source (Claude, Codex, local).

It reads the model string of each launch, passes it through the rules (models.check_launch)
and opens the session on that source's adapter with the bare model name. Every create,
resume, restart, room run and handoff launches through here.
"""

import dataclasses
import sys
from collections.abc import Mapping

from claude_sessions.agents.adapter import (
    AgentAdapter,
    AgentSession,
    CallLogger,
    LaunchSpec,
    QuestionAsker,
    ToolCallDecider,
)
from claude_sessions.agents.capabilities import (
    REQUIRED_CAPABILITIES,
    Capability,
    require_capabilities,
)
from claude_sessions.models import (
    Launch,
    ModelRef,
    ModelRefused,
    Source,
    check_launch,
    parse_ref,
    read_inputs,
)
from claude_sessions.models.abliterated import is_abliterated

NOT_INSTALLED_WORDS = {
    Source.CLAUDE: "Claude isn't installed.",
    Source.CODEX: "Codex agents run only on the Linux install for now."
    if sys.platform == "win32"
    else "Codex isn't installed.",
    # The local agent is OpenCode, which only the Linux install sets up.
    Source.LOCAL: "Local agents run only on the Linux install for now."
    if sys.platform == "win32"
    else "OpenCode isn't installed.",
}


# An adapter runs abliterated models only once it sets GUARDS_ABLITERATED = True, which says
# its tool gate asks limits_now() on every call and its start awaits pins' checks.require().
GUARDS_ABLITERATED = "guards_abliterated"
UNGUARDED_WORDS = "Abliterated models aren't supported yet."


class RoutingAdapter:
    """Picks the adapter by the model's source (see the module doc)."""

    name = "router"
    capabilities: frozenset[Capability] = REQUIRED_CAPABILITIES

    def __init__(self, adapters: Mapping[Source, AgentAdapter]) -> None:
        """Route to `adapters`, one per installed source.

        Raises:
            AdapterRefusedError: One of them lacks part of the minimum.
        """
        for adapter in adapters.values():
            require_capabilities(adapter.name, adapter.capabilities)
        self._adapters = dict(adapters)

    def adapter_for(self, ref: ModelRef) -> AgentAdapter:
        """The adapter that runs ref's source.

        Raises:
            ModelRefused: That source has none.
        """
        adapter = self._adapters.get(ref.source)
        if adapter is None:
            raise ModelRefused(NOT_INSTALLED_WORDS[ref.source])
        return adapter

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> AgentSession:
        """Check spec's model and open the session on its source (see AgentAdapter.open).

        Raises:
            ModelRefused: The rules don't allow the model, or its source isn't installed.
        """
        ref = parse_ref(spec.model)
        inputs = read_inputs()
        capped = check_launch(Launch(ref, spec.role, spec.private is not None), inputs)
        adapter = self.adapter_for(ref)
        is_cut = is_abliterated(ref, inputs.choices.abliterated.marked)
        if is_cut and getattr(adapter, GUARDS_ABLITERATED, False) is not True:
            raise ModelRefused(UNGUARDED_WORDS)
        spec = dataclasses.replace(spec, model=capped.model, is_abliterated=is_cut)
        return adapter.open(spec, decide, ask, log_call)
