"""decide and revise: the decider's two model calls (spec 7.6, and 7.16's revise round).

Each call's answer is parsed into ProposedTrades; malformed items are dropped and
reported, never fatal to the batch.
"""

from collections.abc import Collection
from dataclasses import dataclass

from trading_desk.agents.decider.call import CallConfig
from trading_desk.agents.decider.parse import parse_trades
from trading_desk.agents.decider.prompts import (
    DECIDE_SPEC,
    REVISE_SPEC,
    decide_prompt,
    revise_prompt,
)
from trading_desk.agents.decider.stance import with_stance
from trading_desk.agents.decider.trade import ProposedTrade


@dataclass(frozen=True)
class DeciderConfig:
    """The decider's settings.

    Attributes:
        call_config: Its model, timeout, log and runner (Settings.models.decider).
        leveraged_etfs: Symbols code knows are leveraged ETFs (see parse_trades).
        stance: The book's stance paragraph (stance_for), appended to the system prompt;
            decide_and_review sets it per book.
    """

    call_config: CallConfig
    leveraged_etfs: Collection[str] = ()
    stance: str = ""


@dataclass(frozen=True)
class DeciderOutput:
    """One decider call's result.

    Attributes:
        call_id: Its decision-log id.
        trades: The valid trades, in the model's order.
        dropped: Why each malformed item was dropped.
        daily_summary: The EOD summary ("" for other triggers and revise rounds).
    """

    call_id: str
    trades: tuple[ProposedTrade, ...]
    dropped: tuple[str, ...]
    daily_summary: str = ""


async def decide(pack_text: str, packet_id: str, config: DeciderConfig) -> DeciderOutput:
    """First round: ask for trades on the rendered context pack.

    Args:
        pack_text: render_pack's output.
        packet_id: The decision packet's id, for the log.
        config: The decider's settings.

    Returns:
        The parsed trades.

    Raises:
        UsageExhausted, AgentError: From run_agent; nothing is proposed.
    """
    result = await config.call_config.call(
        with_stance(DECIDE_SPEC, config.stance), decide_prompt(pack_text), packet_id
    )
    trades, dropped = parse_trades(result.output["trades"], result.call_id, config.leveraged_etfs)
    summary = result.output["daily_summary"]
    return DeciderOutput(result.call_id, tuple(trades), tuple(dropped), summary)


async def revise(
    pack_text: str, rejected: list[tuple[ProposedTrade, str]], packet_id: str, config: DeciderConfig
) -> DeciderOutput:
    """The one revise round: the decider sees each rejected trade and the reviewer's reason.

    Args:
        pack_text: The same rendered pack as the first round.
        rejected: (trade, reviewer reason) pairs.
        packet_id: The decision packet's id.
        config: The decider's settings.

    Returns:
        The revised trades, at most one per rejected trade (extras are dropped, so a revise
        round can't smuggle in new trades); a trade left out is withdrawn.

    Raises:
        UsageExhausted, AgentError: From run_agent.
    """
    prompt = revise_prompt(pack_text, rejected)
    result = await config.call_config.call(
        with_stance(REVISE_SPEC, config.stance), prompt, packet_id
    )
    trades, dropped = parse_trades(result.output["trades"], result.call_id, config.leveraged_etfs)
    extra = trades[len(rejected) :]
    dropped += [f"{t.proposal.proposal_id} dropped: more trades than were rejected" for t in extra]
    return DeciderOutput(result.call_id, tuple(trades[: len(rejected)]), tuple(dropped))
