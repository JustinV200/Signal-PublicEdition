"""breached_exits: the code-side stop/target check for positions with no broker-side stop.

reconcile() and place() (needs_code_watch) hand back Watches; on each price update the
caller passes them here with the latest prices and sends every hit's close-only Proposal
through broker.place. Pure: no I/O.

Each watch fires once: the caller removes a watch from its set as soon as its exit is
sent, or it fires again on the next price. The proposal_id is
"code-exit-<trade_id>-<attempt>" with the attempt number from the caller (0 by default),
so a watch re-armed after a restart that fires again resumes the same exit order by
client_order_id instead of sending a second close. When a resumed exit's status is
final but not filled (canceled, expired, rejected), the daemon must alert the owner and
fire again with attempt + 1, or the dead order is resumed forever and nothing is sent.
TODO: persist the exit attempt in desk.db (a column like theses.usage_out_attempt, in a
new migration) so a restart doesn't resume an already-dead attempt before moving on.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from trading_desk.broker import Proposal, Watch, crypto_pair, symbol_key

STOP, TARGET = "stop", "target"
PROPOSAL_PREFIX = "code-exit-"
FIRST_ATTEMPT = 0
CRYPTO = "crypto"  # Proposal.asset_class of a crypto order


@dataclass(frozen=True)
class ExitHit:
    """One watch whose exit price was crossed.

    Attributes:
        watch: The watch that fired (remove it once the proposal is sent).
        kind: STOP or TARGET.
        price: The price that crossed it.
        proposal: The close-only market order that exits the position.
    """

    watch: Watch
    kind: str
    price: Decimal
    proposal: Proposal


@dataclass(frozen=True)
class ExitScan:
    """What one price check found.

    Attributes:
        hits: Crossed watches with their exit orders, in watch order.
        unclassified: Crossed watches whose trade has no known asset class, so no exit
            could be built. The daemon alerts the owner about each (once).
    """

    hits: tuple[ExitHit, ...]
    unclassified: tuple[Watch, ...]


def breached_exits(
    watches: Iterable[Watch],
    prices: Mapping[str, Decimal],
    asset_classes: Mapping[int, str],
    attempts: Mapping[int, int] | None = None,
) -> ExitScan:
    """Watches whose stop or target the latest price crossed, each with its exit order.

    A long exits at price <= stop or >= target; a short at price >= stop or <= target.
    The stop is checked first. Watches with no stop/target (adopted, not yet given one by
    the decider), no price yet, or a zero quantity are skipped.

    Args:
        watches: The code watches.
        prices: Latest price per symbol (compared with symbol_key, so "BTC/USD" matches
            "BTCUSD").
        asset_classes: trade_id -> Proposal asset class (watch_asset_classes).
        attempts: trade_id -> exit attempt number for the proposal id (missing: 0).

    Returns:
        The hits, plus crossed watches that couldn't be turned into an order.
    """
    latest = {symbol_key(symbol): price for symbol, price in prices.items()}
    hits, unclassified = [], []
    for watch in watches:
        price = latest.get(symbol_key(watch.symbol))
        if price is None or watch.stop is None or watch.target is None or watch.qty == 0:
            continue
        kind = _crossed(watch.qty > 0, price, watch.stop, watch.target)
        if kind is None:
            continue
        asset_class = asset_classes.get(watch.trade_id)
        if asset_class is None:
            unclassified.append(watch)
            continue
        attempt = (attempts or {}).get(watch.trade_id, FIRST_ATTEMPT)
        hits.append(ExitHit(watch, kind, price, _exit_proposal(watch, asset_class, attempt)))
    return ExitScan(tuple(hits), tuple(unclassified))


def _crossed(is_long: bool, price: Decimal, stop: Decimal, target: Decimal) -> str | None:
    """STOP, TARGET or None. A short loses as the price rises, so its checks flip."""
    if (price <= stop) if is_long else (price >= stop):
        return STOP
    if (price >= target) if is_long else (price <= target):
        return TARGET
    return None


def _exit_proposal(watch: Watch, asset_class: str, attempt: int) -> Proposal:
    """A close-only market order for the whole watched quantity (the broker caps it at
    what's held and never opens with it). Stop/target only fill Proposal's required
    fields: a close gets no bracket."""
    return Proposal(
        proposal_id=f"{PROPOSAL_PREFIX}{watch.trade_id}-{attempt}",
        # Alpaca orders want "ETH/USD" though its positions (the watch) say "ETHUSD".
        symbol=crypto_pair(watch.symbol) if asset_class == CRYPTO else watch.symbol,
        asset_class=asset_class,
        side="sell" if watch.qty > 0 else "buy",
        # breached_exits skips watches without them, so neither is None here.
        stop=watch.stop,  # type: ignore[arg-type]
        target=watch.target,  # type: ignore[arg-type]
        qty=abs(watch.qty),
        close_only=True,
    )
