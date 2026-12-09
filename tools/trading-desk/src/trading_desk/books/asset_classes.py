"""watch_asset_classes: each watched trade's asset class, as a broker Proposal names it.

A Watch doesn't carry its asset class, but a closing Proposal needs one. Desk trades store
the proposal's own class in trades.instrument; adopted trades store Alpaca's position
asset_class, which is mapped here.
"""

import sqlite3
from collections.abc import Iterable

from trading_desk.broker import Watch

# trades.instrument -> Proposal.asset_class (Alpaca's names for adopted trades included).
INSTRUMENT_CLASSES = {
    "equity": "equity",
    "option": "option",
    "crypto": "crypto",
    "us_equity": "equity",
    "us_option": "option",
}


def watch_asset_classes(db: sqlite3.Connection, watches: Iterable[Watch]) -> dict[int, str]:
    """trade_id -> Proposal asset class for each watch whose trade has a known instrument.

    A watch whose trade is missing or has an instrument not in INSTRUMENT_CLASSES is left
    out (its exit can't be sent on a guess): breached_exits then reports it as
    unclassified once it crosses, so the daemon alerts while every other exit still goes.
    """
    classes = {}
    for watch in watches:
        row = db.execute("SELECT instrument FROM trades WHERE id = ?", (watch.trade_id,)).fetchone()
        instrument = row["instrument"] if row else None
        if instrument in INSTRUMENT_CLASSES:
            classes[watch.trade_id] = INSTRUMENT_CLASSES[instrument]
    return classes
