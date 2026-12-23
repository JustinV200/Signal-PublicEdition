"""Triage prompt: the system instructions, the output schema and the per-batch user content.

Code-written flag fields go in as plain text; news headlines are outside text and go through
frame_untrusted (spec 13).
"""

from collections.abc import Iterable, Sequence

from trading_desk.agents.runtime import OutputSchema, frame_untrusted
from trading_desk.watcher import Flag

MIN_CADENCE_MINUTES = 5
MAX_CADENCE_MINUTES = 240

SCHEMA: OutputSchema = {"escalate": bool, "reason": str, "cadence": list, "kg_writes": list}

SYSTEM_PROMPT = f"""You are the triage desk for a small trading bot. You get a batch of flags \
raised by code (big moves, day moves, volume spikes, news hits, price near a stop or target, \
a held stock reporting earnings soon, a fresh earnings report with its surprise).
Decide whether the batch is worth waking the expensive trade decider now.
- escalate: true only if something plausibly needs a trade decision; reason: one short sentence.
- cadence: optional list of {{"symbol": "...", "minutes": N}} asking to stream a symbol for \
{MIN_CADENCE_MINUTES}-{MAX_CADENCE_MINUTES} minutes. Only symbols in this batch or held.
- kg_writes: optional list of short plain-text takeaways worth remembering (one sentence each).
Use empty lists when there is nothing to add."""


def build_user_content(flags: Sequence[Flag], held: Iterable[str]) -> str:
    """The prompt body: held symbols, then one block per flag (news framed as untrusted)."""
    parts = [f"Held symbols: {', '.join(sorted(held)) or 'none'}", f"Flags ({len(flags)}):"]
    for number, flag in enumerate(flags, 1):
        parts.append(
            f"{number}. {flag.symbol} {flag.kind} priority={flag.priority} "
            f"at={flag.at.isoformat()} detail: {flag.detail}"
        )
        if flag.news is not None:
            parts.append(frame_untrusted("news", {"headline": flag.news.headline}, "Headline:"))
    return "\n".join(parts)
