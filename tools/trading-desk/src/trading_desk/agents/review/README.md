# trading_desk.agents.review

The fresh-context Opus day reviewer (spec 7.16) and the loop that runs a reviewed decision: decider, reviewer, one revise round, reviewer.

## Public API

- `decide_and_review(pack, packet_id, setup) -> ReviewedBatch` (`approved`, `dropped`, `daily_summary`). `ReviewSetup(decider, reviewer)` holds the `DeciderConfig` and the reviewer's `CallConfig`; `setup.for_book(preset)` sets the decider's stance, and every decider and reviewer call in the loop gets the stance for `pack.preset`. Rejected trades go back to the decider once with the reasons; revisions are reviewed by a new reviewer call; the revise round (both calls) also sees the orders the first review approved (framed `approved_orders`), so a duplicate can be rejected; a second rejection drops the trade. Drops are logged (`logging`) and returned for the journal. `UsageExhausted` from any call propagates, so nothing is placed; another failed decider or first-review call propagates too, while a failed revise round only drops the rejected trades.
- `trade_source(pack, symbol) -> str`: the code-set tag for what started a trade (`ReviewedBatch.approved` trades carry it as `ProposedTrade.source`; the journal stores it in `trades.source`). Precedence: the symbol's own flags (an option counts as its underlying) `news_hit` -> `news`, then `near_stop`, `near_target`, `big_move`, `day_move`, then `research` (a research idea on the symbol in the pack's `research` brief), then `volume_spike`; with none, a `premarket`/`eod`/`interrupt` trigger's name; else `other`.
- `review_trades(pack_text, trades, packet_id, config, *, stance="") -> {proposal_id: Verdict(approve, reason)}`: one `day_reviewer` call. It gets the rendered context pack and `trade_view` of each order only (framed as untrusted `proposed_orders`: the thesis text is model-written), never the decider's conversation or raw answer. Its prompt has it argue the bear case first and reject a news-driven entry by default when the move since the headline already covers most of the entry-to-target distance, or the thesis `priced_in` is weak or ignores the numbers. With a `stance`, it is told to judge each order by that book's stance (the one its decider got), so an active aggressive book isn't held to the conservative bar. A trade with no valid verdict is rejected; two verdicts for one trade, a rejection wins.

## Files

`review.py` (the reviewer call and its prompt), `gate.py` (the loop), `source.py` (source tags).

## Depends on

`trading_desk.agents.context`, `trading_desk.agents.decider`, `trading_desk.agents.runtime`, `trading_desk.broker` (`symbol_key`), `trading_desk.watcher` (flag kinds), the standard library.
