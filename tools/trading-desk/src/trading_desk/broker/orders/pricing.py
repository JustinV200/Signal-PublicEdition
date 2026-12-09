"""Order cost in code (spec 7.2): the guards' est_cost never comes from the model.

Cost = size x unit price x contract multiplier, plus a buffer for fees and slippage. The
unit price is the worse of bid and ask (higher cost means stricter guards), or the limit
price for a limit order when that is higher. A notional order costs its notional plus the
buffer. A one-sided or stale quote can't price an order, so nothing is sent.
"""

from datetime import datetime, timedelta
from decimal import Decimal

from trading_desk.broker.orders.proposal import Proposal
from trading_desk.broker.transport.errors import BrokerError
from trading_desk.broker.transport.quotes import Quote

# Fees and slippage on top of the quoted price (spec 7.2: they count against the pot).
FEE_SLIPPAGE_BUFFER = Decimal("0.005")
# One US equity option contract covers 100 shares.
OPTION_MULTIPLIER = Decimal(100)
# Older quotes don't price an order. Thin IEX/indicative quotes outside regular hours can
# go this long without updating, so a stock order then is refused rather than mispriced.
MAX_QUOTE_AGE = timedelta(minutes=5)


def unit_cost(proposal: Proposal, quote: Quote, now: datetime) -> Decimal:
    """Estimated cost of one share/contract/coin, buffer included.

    Args:
        proposal: The order (symbol, asset class, limit price).
        quote: The latest quote for its symbol.
        now: The current time (timezone-aware), to age the quote.

    Raises:
        BrokerError: A bid or ask at or below 0, or a quote older than MAX_QUOTE_AGE.
    """
    if quote.bid <= 0 or quote.ask <= 0:
        raise BrokerError(f"one-sided quote for {proposal.symbol}: {quote.bid}/{quote.ask}")
    if now - quote.at > MAX_QUOTE_AGE:
        raise BrokerError(f"stale quote for {proposal.symbol} from {quote.at.isoformat()}")
    price = max(quote.bid, quote.ask, proposal.limit_price or Decimal(0))
    multiplier = OPTION_MULTIPLIER if proposal.asset_class == "option" else Decimal(1)
    return price * multiplier * (1 + FEE_SLIPPAGE_BUFFER)


def notional_cost(notional: Decimal) -> Decimal:
    """Estimated cost of a notional (USD) order, buffer included."""
    return notional * (1 + FEE_SLIPPAGE_BUFFER)
