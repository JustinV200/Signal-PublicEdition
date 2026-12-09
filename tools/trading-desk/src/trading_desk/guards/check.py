"""check_order: the one gate every order passes before the broker client sends it.

Composes the pot cap (spec 7.2), buying-power guard (7.3), preset rules (7.1) and hard
limits (7.17). Pure logic, no network. Limit values come only from the read-only config
Settings; nothing here can change them. Closing orders always pass, so exits keep
working while a limit is tripped.
"""

from dataclasses import replace

from trading_desk.config import Book, Preset, Settings
from trading_desk.guards.data import ALLOW, CLIP, REJECT, BookState, Decision, OrderIntent, Reason
from trading_desk.guards.hard_limits import DRAWDOWN, exposure_trips, state_trips
from trading_desk.guards.margin_guard import check_buying_power
from trading_desk.guards.pot_cap import check_pot_cap
from trading_desk.guards.preset_rules import check_instruments, check_threshold
from trading_desk.guards.sizing import check_position_size, resize

# The only margin rule implemented; any other [pdt] mode fails closed.
SUPPORTED_PDT_MODE = "intraday_margin"


def check_order(intent: OrderIntent, state: BookState, settings: Settings) -> Decision:
    """Decide whether an order may be sent, and at what size.

    Args:
        intent: The order.
        state: The book and account snapshot taken just before sending.
        settings: The loaded config; the book's preset and limits come from here.

    Returns:
        A Decision: ALLOW, CLIP (send at new_size) or REJECT, with every reason. Book
        trips (daily loss, drawdown, orders per hour) are reported even for closing
        orders, which still pass; exposure trips only for an order that passed every
        other rule. The caller should alert once per trip, not once per order.
    """
    book = _find_book(settings, intent.book)
    if book is None:
        return Decision(REJECT, reasons=(Reason("unknown_book", f"no book {intent.book!r}"),))
    trips = state_trips(book.name, state, settings.limits_for(book))
    halt = any(trip.limit == DRAWDOWN for trip in trips)
    if not intent.is_opening:
        return Decision(ALLOW, trips=trips, halt_book=halt)
    reasons = _entry_rejections(intent, state, settings.preset_for(book), settings)
    reasons += [Reason(trip.limit, trip.message) for trip in trips]
    if reasons:
        return Decision(REJECT, reasons=tuple(reasons), trips=trips, halt_book=halt)
    decision = _sized_decision(intent, state, book, settings)
    return replace(decision, trips=trips + decision.trips, halt_book=halt)


def _sized_decision(
    intent: OrderIntent, state: BookState, book: Book, settings: Settings
) -> Decision:
    """Clip to max per position, then check the exposure limits at the size to be sent.
    A core order isn't clipped: its size comes from the book's configured core weights."""
    new_size, size_reasons = (
        (None, [])
        if intent.is_core
        else check_position_size(intent, state, settings.preset_for(book))
    )
    if size_reasons and new_size is None:
        return Decision(REJECT, reasons=tuple(size_reasons))
    sent = resize(intent, new_size) if new_size is not None else intent
    trips = exposure_trips(sent, state, settings.limits_for(book))
    if trips:
        reasons = tuple(Reason(trip.limit, trip.message) for trip in trips)
        return Decision(REJECT, reasons=reasons, trips=trips)
    action = CLIP if new_size is not None else ALLOW
    return Decision(action, new_size, tuple(size_reasons))


def _find_book(settings: Settings, name: str) -> Book | None:
    """The configured book with this name, or None."""
    return next((book for book in settings.books if book.name == name), None)


def _entry_rejections(
    intent: OrderIntent, state: BookState, preset: Preset, settings: Settings
) -> list[Reason]:
    """Every rule that rejects an opening order outright (hard limits aside)."""
    if settings.pdt.mode != SUPPORTED_PDT_MODE:
        return [Reason("pdt_mode", f"pdt mode {settings.pdt.mode!r} is not implemented")]
    reasons: list[Reason] = []
    if state.halted:
        reasons.append(Reason("halted", "this book is halted until the owner resumes it"))
    reasons += check_instruments(intent, state, preset)
    if not intent.is_core:
        # A core order has no EV or probability: code buys it to config weights.
        reasons += check_threshold(intent, preset)
    reasons += check_pot_cap(intent, state)
    reasons += check_buying_power(intent, state, preset, settings.pdt)
    return reasons
