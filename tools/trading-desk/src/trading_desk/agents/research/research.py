"""run_research: the once-a-day pre-market research call (Opus with web search and fetch).

The daemon calls it before the pre-market decision run and stores the brief (store.py);
the ideas then ride in every book's decider pack for the rest of the trading day. The
deciders and the day reviewer stay tool-less: only this role reads the web.
"""

from trading_desk.agents.context import ResearchBrief
from trading_desk.agents.decider import CallConfig
from trading_desk.agents.research.parse import parse_brief
from trading_desk.agents.research.prompt import SPEC, ResearchInputs, build_user_content


async def run_research(inputs: ResearchInputs, config: CallConfig) -> ResearchBrief:
    """Run the researcher for inputs.day and validate its answer.

    Args:
        inputs: The day, watchlists, held symbols and watcher ranking.
        config: Settings.models.research, [research] timeout_seconds and the decision log.

    Returns:
        The day's brief (possibly no ideas).

    Raises:
        AgentError: The call failed (UsageExhausted included); the caller carries on
            without ideas.
    """
    packet_id = f"research-{inputs.day.isoformat()}"
    result = await config.call(SPEC, build_user_content(inputs), packet_id)
    return parse_brief(result.output, inputs.day, inputs.stocks + inputs.crypto, inputs.sleeve)
