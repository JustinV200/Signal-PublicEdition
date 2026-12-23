"""Pure formatters for the through-the-day texts: escalated news, decisions, the pass digest.

Headlines, triage reasons, decider reason lines and reviewer lines are untrusted outside or
model text, so every one goes through clean_text (one line, no links, trimmed). Book names,
triggers and order phrases are code-written.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from trading_desk.books import MARKET_TZ
from trading_desk.notify.clean import ELLIPSIS, clean_text

HEADLINE_CHARS = 120
TRIAGE_REASON_CHARS = 120
REASON_CHARS = 160
DROPPED_CHARS = 160
PASS_WHY_CHARS = 80
# Order phrases are code-written but carry the model's symbol; legs make them ~40 chars each.
ORDER_CHARS = 300
# Whole-text caps: one decision text (more texts carry the rest), and one digest.
# A decision text stays below the digest cap so one held decision plus the digest's head
# still fits in a digest whole (held texts are never trimmed there).
MAX_TEXT_CHARS = 800
MAX_DIGEST_CHARS = 900
ITEM_SEPARATOR = " | "


@dataclass(frozen=True)
class OrderNote:
    """One decided trade for the decision text.

    Attributes:
        order: Code-written order phrase, e.g. "BUY 10 XYZ at market".
        outcome: Code-written, e.g. "placed" or "blocked by pot_cap".
        reason: The trade's reason_line (model text, untrusted; cleaned and trimmed here).
    """

    order: str
    outcome: str
    reason: str


def news_text(
    symbols: Sequence[str], headline: str, reasons: Sequence[str], books: Sequence[str]
) -> str:
    """One escalated story: its symbols, headline, why triage escalated, the books it went to."""
    why = clean_text("; ".join(reasons), TRIAGE_REASON_CHARS) or "no reason given"
    return (
        f"News {', '.join(symbols)}: {clean_text(headline, HEADLINE_CHARS)}. "
        f"Triage: {why}. Sent to: {', '.join(books) or 'no book (all paused)'}."
    )


def decision_texts(
    book: str, trigger: str, notes: Sequence[OrderNote], dropped: Sequence[str]
) -> list[str]:
    """One book's decision cycle: each trade's outcome and reason, then the reviewer's drops.

    Nothing is cut: items that don't fit in MAX_TEXT_CHARS go on in further texts, each
    with the same "[book] Decision (trigger)" head. Every item fits on its own (the
    untrusted parts are trimmed; order phrases are short and code-written).
    """
    items = [
        f"{clean_text(note.order, ORDER_CHARS)} {note.outcome}. "
        f"{_sentence(note.reason or 'Why: not stated', REASON_CHARS)}"
        for note in notes
    ]
    items += [f"Not placed: {_sentence(line, DROPPED_CHARS)}" for line in dropped]
    head = f"[{book}] Decision ({trigger}): "
    texts: list[str] = []
    for item in items:
        if texts and len(texts[-1]) + len(ITEM_SEPARATOR + item) <= MAX_TEXT_CHARS:
            texts[-1] += ITEM_SEPARATOR + item
        else:
            texts.append(head + item)
    return texts


def _sentence(text: str, limit: int) -> str:
    """Untrusted text cleaned to limit, ending in one full stop (or its "..." if cut)."""
    text = clean_text(text, limit)
    return text if text.endswith(ELLIPSIS) else _without_stop(text) + "."


def _without_stop(text: str) -> str:
    """text minus one trailing full stop; an ending "..." is kept."""
    return text[:-1] if text.endswith(".") and not text.endswith(ELLIPSIS) else text


def pass_line(book: str, subject: str, why: str) -> str:
    """One pass for the digest: "XYZ (aggressive): why"."""
    return f"{subject} ({book}): {clean_text(why, PASS_WHY_CHARS) or 'no trade'}"


def digest_text(since: datetime, passes: Sequence[str], held: Sequence[str]) -> tuple[str, int]:
    """The digest since `since` (shown in ET): texts the rate cap held back first (each
    whole), then the passes in the room left.

    Returns:
        (the text, how many held texts it carries). Held texts that don't fit are only
        counted ("+N more next digest"): the caller keeps them queued. Passes that don't
        fit are counted as "+N more" and not repeated.
    """
    text = f"Since {since.astimezone(MARKET_TZ):%H:%M} ET"
    held_count = 0
    if held:
        # Each held text ends in its own full stop; the section separator adds one.
        # Not trimmed: news and decision texts are already short enough to fit whole.
        trimmed = [_without_stop(entry) for entry in held]
        kept = _fit(trimmed, ITEM_SEPARATOR, len(text))
        held_count = len(kept)
        left = len(held) - held_count
        text += ". Held back by the hourly cap: " + ITEM_SEPARATOR.join(kept)
        text += f" (+{left} more next digest)" if left else ""
    if passes:
        noun = "pass" if len(passes) == 1 else "passes"
        text += f". {len(passes)} {noun}: "
        kept = _fit(list(passes), "; ", len(text))
        left = len(passes) - len(kept)
        text += "; ".join(kept) + (f" (+{left} more)" if left else "")
    return text + ".", held_count


def _fit(entries: list[str], separator: str, used: int) -> list[str]:
    """The leading entries that fit, joined, in what's left of MAX_DIGEST_CHARS (at least
    one, so a digest always makes progress)."""
    kept: list[str] = []
    for entry in entries:
        if kept and used + len(separator.join([*kept, entry])) > MAX_DIGEST_CHARS:
            break
        kept.append(entry)
    return kept
