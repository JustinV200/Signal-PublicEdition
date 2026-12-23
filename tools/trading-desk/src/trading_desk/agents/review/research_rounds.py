"""first_decision: the decider's first round, with as many on-demand research rounds as it asks.

The decider stays tool-less. While its answer asks for research, that answer's trades are
ignored, the new questions go to the lookup (web researcher jobs, daemon side), and the
decider is asked again on the pack plus every finding so far, framed as untrusted. A
question it already asked in this decision (same symbol, same normalised text) is not
searched again: the earlier answer stands and the decider is told it repeated itself. A
round of nothing but repeats withdraws the research offer for the next call, so a decider
stuck on the same question can't loop forever. There is no round limit otherwise; each
job has its own timeout (daemon side). Every round goes in the decision log.
"""

from collections.abc import Awaitable, Callable
from dataclasses import asdict, replace
from typing import Any

from trading_desk.agents.context import ContextPack, render_pack
from trading_desk.agents.decider import (
    DeciderConfig,
    DeciderOutput,
    ResearchAnswer,
    ResearchRequest,
    decide,
    question_key,
    with_findings,
)

# (book, requests, packet_id) -> one answer per request. Raises only UsageExhausted: a
# failed or timed-out question comes back STATUS_UNAVAILABLE.
type ResearchLookup = Callable[
    [str, tuple[ResearchRequest, ...], str], Awaitable[tuple[ResearchAnswer, ...]]
]


async def first_decision(
    pack: ContextPack, packet_id: str, decider: DeciderConfig, lookup: ResearchLookup | None
) -> tuple[DeciderOutput, str, list[str]]:
    """The first decider round and any research rounds it asks for.

    Args:
        pack: The book's context.
        packet_id: The decision packet's id.
        decider: The decider's settings (its stance set; can_research when lookup is set).
        lookup: Runs research questions; None means research is off.

    Returns:
        (the decision to review: the first answer without research requests, the pack
        text it was made on (with the findings), drop lines for ignored trades).

    Raises:
        UsageExhausted, AgentError: From a decider call or the lookup.
    """
    pack_text = render_pack(pack)
    decision = await decide(pack_text, packet_id, decider)
    answers: dict[tuple[str | None, str], ResearchAnswer] = {}
    dropped: list[str] = []
    round_number = 0
    while decision.research and lookup is not None:
        round_number += 1
        if decision.trades:
            dropped.append(
                f"{len(decision.trades)} trades ignored: research round {round_number} asked"
            )
        new, repeated = _split(decision.research, answers)
        found = await lookup(pack.book, new, packet_id) if new else ()
        answers.update((question_key(answer.request), answer) for answer in found)
        record = _round_record(round_number, pack.book, found, repeated)
        decider.call_config.log.log_research(packet_id, record)
        # A round of only repeats ends the offer: the next call is told to decide.
        decider = decider if new else replace(decider, can_research=False)
        text = with_findings(pack_text, tuple(answers.values()), repeated, is_final=not new)
        decision = await decide(text, packet_id, decider)
    final_text = with_findings(pack_text, tuple(answers.values())) if answers else pack_text
    return decision, final_text, dropped


def _split(
    requests: tuple[ResearchRequest, ...], answered: dict[tuple[str | None, str], Any]
) -> tuple[tuple[ResearchRequest, ...], tuple[ResearchRequest, ...]]:
    """(questions not asked before in this decision, ones already answered)."""
    new = tuple(r for r in requests if question_key(r) not in answered)
    repeated = tuple(r for r in requests if question_key(r) in answered)
    return new, repeated


def _round_record(
    round_number: int,
    book: str,
    found: tuple[ResearchAnswer, ...],
    repeated: tuple[ResearchRequest, ...],
) -> dict[str, Any]:
    """One round's "research" decision-log fields: new answers and reused questions."""
    return {
        "round": round_number,
        "book": book,
        "answers": [asdict(answer) for answer in found],
        "repeated": [asdict(request) for request in repeated],
    }
