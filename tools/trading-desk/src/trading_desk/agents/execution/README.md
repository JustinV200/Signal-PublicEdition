# trading_desk.agents.execution

Turns reviewed decisions into orders and journal rows: guarded placement with the thesis stored on the trade (spec 7.6, 7.14), and the usage-out closes (spec 7.11). Makes no model calls and sends no texts: it returns what the caller should text.

## Public API

- `place_approved(broker, trades, ledger_for, log, packet_id) -> PlacementReport` (`results`, `errors`, `trips`, `halt_book`). Each trade goes through `broker.place`; whenever its opening leg has a trades row (sent, refused, or answer lost) its `theses` row (thesis, `priced_in` and `usage_out_action`) and the trade's `source` tag are stored, keyed by the opening leg's `client_order_id`. Every leg tried goes into `DecisionLog.log_orders`, grouped by the decider `call_id` that proposed it, even if a later trade fails. Broker errors and unexpected errors are reported per trade (an `AgentError` passes through). `ledger_for()` is called once per trade so the pending cost of trades just sent counts against the next. Trips are deduplicated by limit; the caller texts each once and sets the halted flag on `halt_book`. A trade in one of the book's core symbols (`broker.book.core`) is refused (`REJECT`, reason `core_symbol`; the core belongs to `trading_desk.rebalance`), (and in any symbol still held under an open core trade, `broker.managed_core`), except a qty trade in a configured core symbol while the book has an open agent trade in it: it is sent close-only, so the agent can close its own position but never open one.
- `run_usage_out(broker, ledger_for) -> tuple[UsageOutAction, ...]` (`qty`, `outcomes`, `error`, `is_done`): closes every open trade whose usage-out action is sell; hold trades are untouched. Call it on every exhaustion and again until each action is done. Each run, per trade: its open orders (an unfilled entry, its bracket legs, which would otherwise make Alpaca refuse the close) are canceled; what it holds is its entry's `filled_qty` less its exit legs' fills, capped at what the account holds its way (positions read after the cancels). Alpaca cancels asynchronously (pending_cancel, and the order can still fill), so nothing is sent and nothing is marked done while a run cancels anything or any of the trade's orders isn't final (final: filled, canceled, expired, rejected, replaced; `broker.FINAL_ORDER_STATUSES`). Once settled, nothing held: the trade is done (`theses.usage_out_done_at` and `trades.closed` set). Otherwise a `close_only` market close goes out as `usage-out-<trade_id>-<attempt>`: a re-run resumes that order by `client_order_id` instead of sending another, and close-only means it can never open a position. Done once that order is filled; one that ended canceled, expired or rejected moves to the next attempt (a fresh id) and is sent again at once; if that one is dead too, its status is the action's `error`.
- `store_thesis(db, client_order_id, thesis, source='unknown') -> bool`.

## Known gaps

- With two trades in one symbol, a close that partly filled and then died is resent at the trade's full remaining entry fill (capped at what the account holds), so it can take a little of the other trade's shares. It still can't open a position. (`TODO` in `usage_out.py`.)

## Files

`journal.py` (theses row and usage-out marks), `placement.py`, `entry_orders.py` (cancel a trade's open orders, read its fills), `usage_out.py`.

## Depends on

`trading_desk.agents.decider` (types), `trading_desk.agents.runtime` (`DecisionLog`), `trading_desk.broker`, `trading_desk.guards` (`LimitTrip`), desk.db migrations 0001-0003.
