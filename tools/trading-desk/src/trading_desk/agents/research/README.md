# trading_desk.agents.research

The web researchers (spec 7.7), the only roles with tools (web search and fetch). The once-a-day pre-market run reads the morning's news, suggests up to 5 trade ideas on the watchlists and reviews each held agent position; the on-demand jobs answer questions a decider asks mid-decision. The deciders and the day reviewer have no tools; this output is their only outside view.

## Public API

- `await run_research(inputs, config) -> ResearchBrief`: one `research` role call (`SPEC`: `allowed_tools=WEB_TOOLS`, `("WebSearch", "WebFetch")`; the runtime still isolates the CLI otherwise), then `parse_brief`. `config` is a `decider.CallConfig` with `Settings.models.research` (default `opus`) and `[research] timeout_seconds` (default 1200, longer than other calls). Raises any `AgentError` (`UsageExhausted` included); the daemon logs it and carries on without ideas.
- `ResearchInputs(day, stocks, crypto, sleeve, core, rankings)`: the New York trading day, the `[stream]` watchlists, held symbols with an open agent trade (`sleeve`, to review) and held symbols that are only code-managed core (`core`, no review; the daemon splits them with `broker.agent_trade_symbols`), and the watcher's `(symbol, score)` ranking (framed untrusted in the prompt: it can hold symbols added from news). The prompt requires a review of every sleeve position and a `market_note` naming the major scheduled macro releases today or this week (CPI, jobs report, FOMC and the like).
- `parse_brief(output, day, watchlist, sleeve=()) -> ResearchBrief` (never raises): answer `{"ideas": list, "market_note": str}` plus `holdings` (asked for in the prompt but not a required key, so a missing list costs only the reviews). Each idea needs `symbol`, `side` (`long`/`short`), `thesis` (non-empty), `catalyst`, `why_not_priced_in`, `entry_note` (strings), `stop`/`target` (positive price or null), `horizon` (`day`/`swing`/`long`), `confidence` (0-1, not a bool), `sources` (http(s) URLs; others skipped, at most 5). Any bad field drops the idea; texts are capped (500 chars, market note 800); one idea per symbol; at most 5. Holdings go through `parse_holdings`.
- `parse_holdings(items, sleeve) -> tuple[HoldingReview, ...]` (never raises): one review per sleeve symbol it was given (others dropped): `filings`, `analyst_actions`, `guidance`, `note` (strings, capped at 400), `thesis_status` (`holds`/`weakened`/`broken`/`unclear`), `sources`.
- `await ask_research(request, day, packet_id, config) -> ResearchAnswer`: one on-demand job (`research_ask` role, same web tools) answering one decider `ResearchRequest` (framed untrusted in its prompt: the decider wrote it). Answer `{"findings": str, "sources": list}`; findings capped at 1500 chars, sources checked like the ideas'. Raises `AgentError` (blank findings are `BadAgentOutput`). `config.timeout_seconds` is `[research] on_demand_timeout_seconds`; the daemon also caps each job with it and runs one job per question concurrently.
- `save_brief(db, brief)` / `load_brief(db, day)`: the `research_briefs` table (migration 0007; `holdings` column 0009), one row per day, a rerun replaces it. `save_answers(db, book_id, packet_id, answers)`: one `research_asks` row (0009) per on-demand answer, dated by the trading day.
- `ResearchBrief` / `ResearchIdea` / `HoldingReview` live in `agents.context` (the pack's own types); `ResearchRequest` / `ResearchAnswer` in `agents.decider`.

## Rules

- Everything a researcher writes is untrusted (it reads the web): it is validated here, rendered framed (`research_ideas`, `research_findings`) and labelled in the decider pack, and never executed or followed. The code guards are unchanged; an idea or a finding is not a trade.
- Universe: only symbols on the configured `[stream]` watchlists are kept as ideas (matched with `symbol_key`, so `BTCUSD` becomes `BTC/USD`); held reviews only for the sleeve symbols given. Shortcut: widening the idea universe to symbols the desk doesn't stream is a later step (the decider would need prices for them).
- A trade on a symbol with an idea in today's brief is tagged `research` (`agents.review.trade_source`).

## Files

`prompt.py` (pre-market system prompt, `SPEC`, `ResearchInputs`, user content), `parse.py` (brief validation), `holdings.py` (held reviews), `fields.py` (shared symbol, URL and text checks), `research.py` (`run_research`), `ask.py` (the on-demand job), `store.py` (desk.db).

## Depends on

`trading_desk.agents.context`, `trading_desk.agents.decider` (`RoleSpec`, `CallConfig`, research request/answer types), `trading_desk.agents.runtime`, `trading_desk.books` (`trading_day`), `trading_desk.broker` (`symbol_key`), the standard library.
