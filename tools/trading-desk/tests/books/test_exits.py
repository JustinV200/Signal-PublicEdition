"""breached_exits: long/short stop and target, each turned into a close-only Proposal."""

from decimal import Decimal as D

import pytest

from trading_desk.books import STOP, TARGET, breached_exits
from trading_desk.broker import Watch

# (qty, price, expected kind, expected side). Long: stop 90, target 120; short: the reverse.
CASES = [
    ("10", "90", STOP, "sell"),
    ("10", "120", TARGET, "sell"),
    ("10", "100", None, None),
    ("-10", "120", STOP, "buy"),
    ("-10", "90", TARGET, "buy"),
    ("-10", "100", None, None),
]


@pytest.mark.parametrize(("qty", "price", "kind", "side"), CASES)
def test_breached_exits(qty, price, kind, side):
    stop, target = (D(90), D(120)) if D(qty) > 0 else (D(120), D(90))
    watch = Watch("BTC/USD", D(qty), 7, stop, target, is_adopted=False)
    # Prices keyed without the crypto slash still match the watch.
    hits = breached_exits([watch], {"BTCUSD": D(price)}, {7: "crypto"}, {7: 2}).hits
    if kind is None:
        assert hits == ()
        return
    (hit,) = hits
    proposal = hit.proposal
    assert (hit.kind, proposal.side, proposal.qty) == (kind, side, D(10))
    assert (proposal.close_only, proposal.asset_class, proposal.proposal_id) == (
        True, "crypto", "code-exit-7-2",
    )  # fmt: skip


def test_skipped_and_unclassified_watches_dont_block_others():
    adopted = Watch("AAPL", D(1), 1, None, None, is_adopted=True)
    unpriced = Watch("MSFT", D(1), 2, D(90), D(120), is_adopted=False)
    unknown = Watch("XYZ", D(1), 3, D(90), D(120), is_adopted=False)
    good = Watch("SPY", D(1), 4, D(90), D(120), is_adopted=False)
    prices = {"AAPL": D(1), "XYZ": D(80), "SPY": D(80)}

    scan = breached_exits([adopted, unpriced, unknown, good], prices, {4: "equity"})

    assert [hit.proposal.proposal_id for hit in scan.hits] == ["code-exit-4-0"]
    assert scan.unclassified == (unknown,)


def test_crypto_exit_uses_pair_symbol():
    # Alpaca's positions say "ETHUSD" but its orders only accept "ETH/USD".
    watch = Watch("ETHUSD", D(1), 5, D(90), D(120), is_adopted=False)
    (hit,) = breached_exits([watch], {"ETHUSD": D(80)}, {5: "crypto"}).hits
    assert hit.proposal.symbol == "ETH/USD"
