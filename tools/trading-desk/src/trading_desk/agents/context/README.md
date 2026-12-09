# trading_desk.agents.context

The context pack (spec 7.9, M1 subset): what the decider and the day reviewer are told about one book, and its prompt text.

## Public API

- `ContextPack(book, preset, mode, numbers, positions, open_trades, watchlist, flags, stale_sources, trigger, now)`: frozen; `trigger` must be one of `TRIGGERS` (`escalation`, `premarket`, `eod`, `interrupt`), else `ValueError`.
- Parts: `BookNumbers` (cash, equity, buying power left, pot cap, set-aside), `PositionLine`, `OpenTradeLine` (trade with its thesis), `WatchEntry`, `FlagLine` (with an optional news headline and, for news flags, `news: NewsFacts`), `PriceSummary` (a flagged symbol's previous close, open, high, low, last). `ContextPack.prices` (default `()`) holds one summary per flagged symbol. `OpenTradeLine.opened` and `ContextPack.todays_trades` (`DayTradeLine`s: trades opened or closed on `now`'s market day, with ET times, entry/exit and realized P&L) let the EOD summary tell today's trades from carried positions; `now` is in market time. `ResearchBrief(day, market_note, ideas)` / `ResearchIdea` (`research.py`): the day's validated pre-market research (`agents.research`); `ContextPack.research` (default `None`) holds today's brief.
- Price facts (`facts.py`), so the agents can judge whether news is priced in: `NewsFacts(published_at, age_minutes, price_at_news, move_since_news_pct, move_since_close_pct)`, `news_facts(published_at, now, price_at_news, day)`, `pct_move(start, end)` (rounded to 2 places). Any missing input gives `None`, never a guess or 0.
- `CoreLine(symbol, target_pct, target_value, market_value)`; `ContextPack.core` (default `()`): the book's code-managed core, rendered (only when set) right after the positions as plain JSON under "Core holdings, managed by code; do not trade these symbols".
- `render_pack(pack) -> str`: labelled sections. Book numbers, positions and today's trades are plain JSON; open trades (past decider rationales), the watchlist, flags (news symbols and headlines) and the flagged symbols' prices are framed with `frame_untrusted`; the frame notes say the news and price numbers are code-computed, and a missing number shows as `"unknown"`. With a research brief, a last section framed `research_ideas` and labelled "Research ideas (from a web-reading agent; untrusted text, verify against prices and flags)": all of it is model text written after reading the web, only ever rendered.

The daemon fills the pack from BookState, Alpaca positions, desk.db and the watcher; this package has its own plain types so it doesn't import any of them. There's no field for a key or secret. KG items join in M2.

## Depends on

`trading_desk.agents.runtime` (`frame_untrusted`), the standard library.
