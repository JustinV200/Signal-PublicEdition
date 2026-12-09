# trading_desk.agents.research

The once-a-day pre-market researcher (spec 7.7, first slice): one Opus call with web search and fetch that reads the morning's news and suggests up to 5 trade ideas on the watchlists. The deciders and the day reviewer have no tools; these ideas are their only outside view.

## Public API

- `await run_research(inputs, config) -> ResearchBrief`: one `research` role call (`SPEC`: `allowed_tools=WEB_TOOLS`, `("WebSearch", "WebFetch")`; the runtime still isolates the CLI otherwise), then `parse_brief`. `config` is a `decider.CallConfig` with `Settings.models.research` (default `opus`) and `[research] timeout_seconds` (default 1200, longer than other calls). Raises any `AgentError` (`UsageExhausted` included); the daemon logs it and carries on without ideas.
- `ResearchInputs(day, stocks, crypto, held, rankings)`: the New York trading day, the `[stream]` watchlists, symbols held across books, and the watcher's `(symbol, score)` ranking (framed untrusted in the prompt: it can hold symbols added from news).
- `parse_brief(output, day, watchlist) -> ResearchBrief` (never raises): answer `{"ideas": list, "market_note": str}`. Each idea needs `symbol`, `side` (`long`/`short`), `thesis` (non-empty), `catalyst`, `why_not_priced_in`, `entry_note` (strings), `stop`/`target` (positive price or null), `horizon` (`day`/`swing`/`long`), `confidence` (0-1, not a bool), `sources` (http(s) URLs; others skipped, at most 5). Any bad field drops the idea; texts are capped (500 chars, market note 800); one idea per symbol; at most 5.
- `save_brief(db, brief)` / `load_brief(db, day)`: the `research_briefs` table (migration 0007), one row per day, a rerun replaces it.
- `ResearchBrief` / `ResearchIdea` live in `agents.context` (the pack's own types).

## Rules

- Everything the researcher writes is untrusted (it reads the web): it is validated here, rendered framed (`research_ideas`) and labelled in the decider pack, and never executed or followed. The code guards are unchanged; an idea is not a trade.
- Universe: only symbols on the configured `[stream]` watchlists are kept (matched with `symbol_key`, so `BTCUSD` becomes `BTC/USD`). Shortcut: widening the universe to symbols the desk doesn't stream is a later step (the decider would need prices for them).
- A trade on a symbol with an idea in today's brief is tagged `research` (`agents.review.trade_source`).

## Files

`prompt.py` (system prompt, `SPEC`, `ResearchInputs`, user content), `parse.py` (validation), `research.py` (`run_research`), `store.py` (desk.db).

## Depends on

`trading_desk.agents.context`, `trading_desk.agents.decider` (`RoleSpec`, `CallConfig`), `trading_desk.agents.runtime`, `trading_desk.broker` (`symbol_key`), the standard library.
