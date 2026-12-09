"""Preset entry rules (spec 7.1): instruments allowed and the decision threshold.

An instrument the Alpaca account itself can't trade (options level below 2) counts as not
allowed, and the reason says why so the decider is told. Shorts' equity floor lives in
margin_guard.py; max per position in sizing.py.
"""

from trading_desk.config import Preset
from trading_desk.guards.data import BookState, OrderIntent, Reason

# Alpaca options levels (spikes.md section 3): 2 adds buying calls and puts.
MIN_BUY_OPTIONS_LEVEL = 2
# A plain equity needs one of these (the intent can't tell a stock from an ETF).
PLAIN_EQUITY = ("stock", "etf")


def _needed_instruments(intent: OrderIntent) -> list[str]:
    """The preset instruments an order needs beyond plain equity; all must be allowed."""
    if intent.asset_class in ("option", "crypto"):
        names = [intent.asset_class]
    else:
        names = ["leveraged_etf"] if intent.is_leveraged_etf else []
    if intent.side == "short":
        names.append("short")
    return names


def check_instruments(intent: OrderIntent, state: BookState, preset: Preset) -> list[Reason]:
    """Reject an opening order for an instrument the preset or the account doesn't allow.

    Args:
        intent: The opening order.
        state: The book snapshot (for the account's options level).
        preset: The book's preset.

    Returns:
        One Reason per problem; empty when allowed.
    """
    reasons = [
        Reason("instrument", f"{name} is not allowed on this book's preset")
        for name in _needed_instruments(intent)
        if name not in preset.instruments
    ]
    plain = intent.asset_class == "equity" and not intent.is_leveraged_etf
    if plain and not any(name in preset.instruments for name in PLAIN_EQUITY):
        reasons.append(Reason("instrument", "stocks and ETFs are not allowed on this preset"))
    if intent.side == "short" and intent.asset_class != "equity":
        reasons.append(Reason("instrument", "only stocks and ETFs can be shorted"))
    level = state.options_trading_level
    if intent.asset_class == "option" and level < MIN_BUY_OPTIONS_LEVEL:
        reasons.append(
            Reason(
                "options_level",
                f"the account's options level is {level}; buying calls or puts needs "
                f"level {MIN_BUY_OPTIONS_LEVEL}+",
            )
        )
    return reasons


def check_threshold(intent: OrderIntent, preset: Preset) -> list[Reason]:
    """Reject an opening order whose EV or win probability doesn't beat the preset's.

    Presets with use_threshold off (aggressive) execute every proposal. A missing EV or
    probability fails the check, so a proposal can't skip it by leaving them out.

    Args:
        intent: The opening order with the decider's ev_pct and probability.
        preset: The book's preset.

    Returns:
        One Reason when below the threshold; empty when it passes or there is none.
    """
    if not preset.use_threshold:
        return []
    ev, probability = intent.ev_pct, intent.probability
    # Spec 7.1: strictly above (EV > 2%, p > 0.6).
    is_ev_ok = ev is not None and ev > preset.min_ev_pct
    is_probability_ok = probability is not None and probability > preset.min_probability
    if is_ev_ok and is_probability_ok:
        return []
    return [
        Reason(
            "threshold",
            f"needs EV > {preset.min_ev_pct}% and p > {preset.min_probability}; "
            f"got EV {ev} and p {probability}",
        )
    ]
