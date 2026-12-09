"""Buying-power / intraday-margin guard (spec 7.3, spikes.md section 1). Replaces the PDT count.

An opening order never costs more than the account can pay without a deficit, so an
intraday margin deficit (IMD) can't be created. While Alpaca reports one, every new
entry stops. Margin and shorts need the preset to allow them and equity at or above
margin_min_equity; below that, equity buys are held to non-marginable (cash) buying power.
"""

from decimal import Decimal

from trading_desk.config import PdtRule, Preset
from trading_desk.guards.data import BookState, OrderIntent, Reason


def is_margin_allowed(state: BookState, preset: Preset) -> bool:
    """True when the preset allows margin and equity has reached margin_min_equity."""
    return "margin" in preset.instruments and state.equity >= preset.margin_min_equity


def margin_used(intent: OrderIntent, state: BookState) -> Decimal:
    """Margin/short exposure the order adds: a short's full cost, a buy's cost past cash."""
    if intent.side == "short":
        return intent.est_cost
    if intent.asset_class == "equity":
        return max(intent.est_cost - state.non_marginable_buying_power, Decimal(0))
    return Decimal(0)  # options and crypto can't be bought on margin


def _spend_limit(
    intent: OrderIntent, state: BookState, preset: Preset, pdt: PdtRule
) -> tuple[str, Decimal]:
    """(field name, dollars) this order may spend."""
    if intent.asset_class == "crypto":
        return "non_marginable_buying_power", state.non_marginable_buying_power
    if intent.asset_class == "option":
        return "options_buying_power", state.options_buying_power
    if intent.side == "short" or is_margin_allowed(state, preset):
        # Never assume more leverage than the configured intraday multiple.
        ceiling = state.equity * pdt.intraday_multiplier_max
        return "buying_power", min(state.buying_power, ceiling)
    return "cash buying power", min(state.buying_power, state.non_marginable_buying_power)


def check_buying_power(
    intent: OrderIntent, state: BookState, preset: Preset, pdt: PdtRule
) -> list[Reason]:
    """Every buying-power / margin reason to reject an opening order.

    Args:
        intent: The opening order.
        state: The book snapshot.
        preset: The book's preset (instruments, margin_min_equity).
        pdt: The [pdt] config; only intraday_multiplier_max drives logic here.

    Returns:
        Reasons for: an open margin deficit, a short under margin_min_equity, and a cost
        above the buying power that applies. Empty when the order passes.
    """
    reasons: list[Reason] = []
    if state.has_margin_deficit:
        reasons.append(Reason("margin_deficit", "the account has a margin deficit; no new orders"))
    if intent.side == "short" and state.equity < preset.margin_min_equity:
        reasons.append(
            Reason(
                "margin_min_equity",
                f"shorting needs equity of ${preset.margin_min_equity}; equity is ${state.equity}",
            )
        )
    name, power = _spend_limit(intent, state, preset, pdt)
    if intent.est_cost > power:
        reasons.append(
            Reason("buying_power", f"order costs ${intent.est_cost} but {name} is ${power}")
        )
    return reasons
