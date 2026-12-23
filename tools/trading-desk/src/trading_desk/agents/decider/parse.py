"""parse_trades: the decider's JSON trades -> ProposedTrades; malformed items are dropped.

The model's output is untrusted input at a money boundary: every number is parsed to an
exact Decimal (never via float noise), every field checked, and a bad item is dropped and
logged without touching the rest of the batch. No cost figure is read: the broker prices
orders itself. A trade that may open a position needs a non-blank thesis priced_in; only a
close_only trade (which the broker never lets open anything) may leave it out.
"""

import logging
from collections.abc import Collection
from decimal import Decimal, InvalidOperation
from typing import Any

from trading_desk.agents.decider.reasoning import reasoning_fields
from trading_desk.agents.decider.trade import USAGE_OUT_ACTIONS, ProposedTrade, Thesis
from trading_desk.broker import Proposal

logger = logging.getLogger(__name__)

# No price, size or percentage the desk trades is anywhere near 1e12 or below 1e-12. A
# bigger exponent ("1e999999") is still a finite Decimal but overflows arithmetic later
# (decimal.Overflow in place()), and as a float becomes inf, so it's refused here.
MAX_DECIMAL_EXPONENT = 12


def parse_trades(
    items: list[Any], call_id: str, leveraged_etfs: Collection[str] = ()
) -> tuple[list[ProposedTrade], list[str]]:
    """Convert each item; drop the bad ones.

    Args:
        items: The decider's "trades" list.
        call_id: The decider call's id; proposal ids are f"{call_id}#{index}", so they're
            unique per decision and a retry of the same decision keeps them.
        leveraged_etfs: Symbols code knows are leveraged ETFs. The model can mark more,
            never fewer, so it can't dodge the preset's leveraged-ETF rule.

    Returns:
        (trades, drop reasons). Each reason names the item's index.
    """
    trades: list[ProposedTrade] = []
    dropped: list[str] = []
    for index, item in enumerate(items):
        try:
            trades.append(_parse_item(item, f"{call_id}#{index}", call_id, leveraged_etfs))
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            reason = f"trade {index} dropped: {type(error).__name__}: {error}"
            logger.warning("decider %s: %s", call_id, reason)
            dropped.append(reason)
    return trades, dropped


def _parse_item(
    item: dict[str, Any], proposal_id: str, call_id: str, leveraged_etfs: Collection[str]
) -> ProposedTrade:
    """One item. Raises ValueError/TypeError/KeyError/AttributeError when malformed."""
    close_only = _flag(item, "close_only")
    thesis = _parse_thesis(item["thesis"], is_opening=not close_only)
    symbol = _text(item["symbol"]).upper()
    proposal = Proposal(
        proposal_id=proposal_id,
        symbol=symbol,
        asset_class=_text(item["asset_class"]).lower(),
        side=_text(item["side"]).lower(),
        stop=thesis.stop,
        target=thesis.target,
        is_leveraged_etf=_flag(item, "is_leveraged_etf") or symbol in leveraged_etfs,
        qty=_optional_decimal(item.get("qty")),
        notional=_optional_decimal(item.get("notional")),
        order_type=_text(item.get("order_type", "market")).lower(),
        limit_price=_optional_decimal(item.get("limit_price")),
        extended_hours=_flag(item, "extended_hours"),
        ev_pct=thesis.expected_gain_pct,
        probability=thesis.probability,
        close_only=close_only,
    )
    through = _flag(item, "through_earnings")
    return ProposedTrade(proposal, thesis, call_id, through_earnings=through)


def _parse_thesis(raw: dict[str, Any], is_opening: bool) -> Thesis:
    """The thesis block. Raises ValueError on a bad probability or usage-out action, or a
    missing/blank priced_in when is_opening."""
    probability = float(_decimal(raw["probability"]))
    if not 0 <= probability <= 1:
        raise ValueError(f"probability must be 0-1, got {probability}")
    usage_out = _text(raw["usage_out"]).lower()
    if usage_out not in USAGE_OUT_ACTIONS:
        raise ValueError(f"usage_out must be one of {USAGE_OUT_ACTIONS}, got {usage_out!r}")
    return Thesis(
        expected_gain_pct=float(_decimal(raw["expected_gain_pct"])),
        stop=_decimal(raw["stop"]),
        target=_decimal(raw["target"]),
        probability=probability,
        horizon=_text(raw["horizon"]),
        rationale=_text(raw["rationale"]),
        usage_out=usage_out,
        priced_in=_text(raw.get("priced_in")) if is_opening else _optional_text(raw, "priced_in"),
        **reasoning_fields(raw),
    )


def _decimal(value: object) -> Decimal:
    """A JSON number or numeric string as a finite Decimal of sane magnitude (0, or
    between 1e-12 and 1e12 in size). Raises ValueError otherwise."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        raise ValueError(f"not a number: {value!r}")
    try:
        # str() first so a JSON float becomes its shortest decimal, not binary noise.
        number = Decimal(str(value).strip())
    except InvalidOperation as error:
        raise ValueError(f"not a number: {value!r}") from error
    if not number.is_finite():
        raise ValueError(f"not finite: {value!r}")
    if number and abs(number.adjusted()) > MAX_DECIMAL_EXPONENT:
        raise ValueError(f"out of range: {value!r}")
    return number


def _optional_decimal(value: object) -> Decimal | None:
    """None stays None; anything else must be a number."""
    return None if value is None else _decimal(value)


def _text(value: object) -> str:
    """A non-empty string, stripped. Raises ValueError otherwise."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"expected a non-empty string, got {value!r}")
    return value.strip()


def _optional_text(raw: dict[str, Any], key: str) -> str:
    """An optional string field, stripped ("" when absent or null)."""
    value = raw.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string, got {value!r}")
    return value.strip()


def _flag(item: dict[str, Any], key: str) -> bool:
    """An optional boolean; anything but true/false/absent is an error (no truthy strings)."""
    value = item.get(key, False)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be true or false, got {value!r}")
    return value
