# trading_desk.agents.decider

The Opus decider (spec 7.6): one model call that turns a rendered context pack into validated broker `Proposal`s, each with a thesis and a usage-out action, plus the one revise round the day reviewer allows (spec 7.16).

## Public API

- `decide(pack_text, packet_id, config) -> DeciderOutput` (`call_id`, `trades`, `dropped`, `daily_summary`; the summary is asked for on the `eod` trigger and is "" otherwise).
- `revise(pack_text, rejected, packet_id, config) -> DeciderOutput`: `rejected` is `(trade, reviewer reason)` pairs, framed as untrusted (`rejected_orders`) since both are model-written. At most one trade comes back per rejected one; one left out is withdrawn.
- `DeciderConfig(call_config, leveraged_etfs=(), stance="")`: the decider's settings. `stance` is appended to the shared system prompt; `decide_and_review` sets it per book.
- `STANCES`, `stance_for(preset) -> str`: each preset's stance paragraph. conservative passes by default and takes only clear catalyst-backed edges; balanced takes well-reasoned setups, news or not (watcher ranking with momentum or trend, research ideas); aggressive is expected to be invested and active, with passing all day rare. A custom or unknown preset gets balanced's. Every book keeps the shared skeptical-news paragraph and the `priced_in` rule. `with_stance(spec, text) -> RoleSpec` appends a paragraph to a spec's system prompt ("" leaves it unchanged).
- `CallConfig(model, timeout_seconds, log, run=run_agent)`: one role's call settings, also used by the reviewer; `call(spec, user_content, packet_id)`. `RoleSpec(role, system_prompt, schema, allowed_tools=())`: what one kind of call is (the decider and reviewer stay tool-less; the researcher passes web tools). `AgentRunner` is `run`'s type.
- `ProposedTrade(proposal, thesis, call_id, source=SOURCE_UNKNOWN)` (`source` is set by code after review, `agents.review.trade_source`), `Thesis(expected_gain_pct, stop, target, probability, horizon, rationale, usage_out, priced_in='')`, `USAGE_OUT_SELL`/`USAGE_OUT_HOLD`, `SOURCE_UNKNOWN`.
- `parse_trades(items, call_id, leveraged_etfs=()) -> (trades, drop reasons)`: every number to an exact `Decimal` (JSON floats via `str`), every field checked, numbers outside 1e-12..1e12 in size refused (a huge exponent would overflow later); a bad item is dropped and logged, never fatal. `proposal_id` is `f"{call_id}#{index}"`. `ev_pct` and `probability` on the `Proposal` come from the thesis (expected gain is the EV the preset threshold checks). `is_leveraged_etf` is the model's flag OR code's list, so the model can't clear it. `priced_in` (why the edge isn't already in the price) must be a non-blank string unless the item sets `close_only: true`, which goes on the `Proposal` so the broker never lets it open anything. No cost is read: the broker prices orders.
- `trade_view(trade) -> dict`: the order fields (with `close_only`) and thesis (with `priced_in`), the only view of a trade the reviewer and the revise round get.

## Files

`trade.py` (types, `trade_view`), `parse.py`, `prompts.py` (shared system prompt, schemas, user prompts), `stance.py` (per-preset stances), `call.py` (`CallConfig`), `decide.py`.

## Depends on

`trading_desk.agents.runtime`, `trading_desk.broker` (`Proposal`), the standard library.
