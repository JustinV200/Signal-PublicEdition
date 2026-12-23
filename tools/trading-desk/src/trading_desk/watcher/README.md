# trading_desk.watcher

The code-tier market watcher (spec 7.4): one shared stock stream (IEX trades + minute bars) and one crypto stream for every book, the core news poll, signals on each symbol's recent bars, a ranked watchlist, and flags that Haiku triage (7.5) drains in batches.

## Public API

- `Watcher(stream, signals, clock)`: the state, no I/O. `stream`/`signals` are `settings.stream` / `settings.signals`.
  - Inputs: `on_bar(Bar)`, `on_trade(Trade)`, `on_news(items)`.
  - State from the daemon: `set_held(stocks, crypto)` (pinned), `set_watchlist(stocks, crypto)` (best first), `set_watches(watches)` (`broker.reconcile`'s `Watch` list; call again when it changes).
  - Agents: `add_symbol(symbol, until) -> str | None` (None = accepted, else the reason). Crypto is written `BASE/QUOTE`.
  - Outputs: `stock_symbols()`, `crypto_symbols()`, `news_symbols()` (streamed symbols plus crypto news proxies), `ranked()` (`(symbol, SymbolSignals)`, best first), `score(symbol)`, `drain() -> tuple[Flag, ...]` (highest priority first).
- `build_feeds(settings, watcher, clock) -> MarketFeeds`: the real streams and news poll (news only when `[sources] alpaca_news`). `await feeds.run(watcher)` runs them; `feeds.stale_sources()` names inputs that are down (`stocks_stream`, `crypto_stream`, `alpaca_news`) for the context pack. `data_book(settings)`: the book whose keys market data uses (first paper book).
- `Flag` (`symbol`, `kind`, `detail`, `at`, `priority` 0-100, `news`, `news_price`), kinds `BIG_MOVE`, `DAY_MOVE`, `VOLUME_SPIKE`, `NEWS_HIT`, `NEAR_STOP`, `NEAR_TARGET`, `EARNINGS_SOON`, `EARNINGS_REPORTED` (the last two raised by the daemon from Finnhub data, `trading_desk.fundamentals`, through `Watcher.raise_flags(flags)`; cooldowns apply). `priority_for(kind, is_held)`. Base priorities: near stop 80, earnings reported 65, big move 60, day move 55, near target 50, earnings soon 45 (held only), news hit 40, volume spike 30. `detail` is code-written; `news.headline` is untrusted and must go through `agents.runtime.frame_untrusted`. A news hit's `at` is the story's publish time and `news_price` the price at or just before it, read from the bar window when the flag is raised (`market.price_before`: last bar ended by then, or the open of the bar it falls in; `None` if the bars don't reach back or ended over 5 min before).
- `AlpacaDayStats(book, clock).fetch(symbols) -> {symbol: DayStats}` (`prev_close`, `open`, `high`, `low`, `last`; `None` = unknown): one Alpaca snapshot call per asset class for all symbols given. Before today's first session the latest daily bar is the last session's, so it gives `prev_close` and today's open/high/low stay `None`. `DayStatsSource` is its protocol (tests pass fakes).
- Building blocks (tests and later packages): `SymbolSet`, `FlagBuffer`, `NewsPoller`, `NewsFeed`, `NewsItem`, `StreamRunner`, `StreamTarget`, `StreamHooks`, `Backoff`, `Bar`, `Trade`, `SymbolSignals`.

## Rules

- **Symbols:** held symbols first (pinned), then unexpired agent adds, then watchlist symbols by score until `[stream] max_symbols`. The set is recomputed each time, so an add pushes out the lowest-ranked watchlist symbol (held symbols are never pushed out) and its expiry brings it back. An add is refused when held symbols and adds already fill the cap. The crypto stream has no cap.
- **Signals** (`[signals]`, 1-minute bars, `window_bars` kept): momentum = % close change over `momentum_bars`; volatility = stdev of bar returns (%); volume ratio = last volume / mean of the earlier bars; baseline = that mean x the last close (dollars per bar). **Score** = |momentum %| x max(volume ratio, 1): a move on heavy volume ranks first; quiet symbols score 0 and keep the watchlist order.
- **Flags:** big move (|momentum| >= `big_move_pct`), day move (last price vs the previous daily close >= `day_move_pct_stocks` / `_crypto`, from the day stats the daemon passes to `Watcher.on_day_stats` each triage tick; for crypto that close is the price when today's daily bar opened; each direction flags once per step (1x, 2x, ... the threshold) until a new daily bar brings a new reference), volume spike (ratio >= `volume_spike_multiple`, and the price moved >= `volume_min_move_pct` over `momentum_bars`, and the bars before averaged >= `volume_min_baseline_usd_stocks` / `_crypto` dollars per bar, and for stocks the bar is past the first `volume_open_skip_minutes` after 9:30 ET; its detail gives the ratio, the baseline and the signed move), news hit (story tagged with a held or streamed symbol, or with a news proxy of a streamed crypto pair), near stop / near target (price within `near_level_pct` of a code-watched position's level, or past it; direction-aware for shorts). Held symbols get +15 priority. The same symbol + kind (+ news id) inside `cooldown_seconds` is dropped, except day moves (each step already flags once).
- **Streams:** raw `websockets` against Alpaca's JSON protocol, not alpaca-py's stream clients (their `run()` owns the event loop, subscribing from inside the loop blocks, and their silent reconnect leaves no gap-fill hook). Backoff 1 s doubling to 60 s, starting over only after a session that delivered a trade/bar or stayed up 60 s; a 406 (another process holds the one connection per login), 401/402 (bad keys) or 409 (not in the plan) waits 60 s doubling to 10 min and logs an error. Handshake frames time out after 15 s. After a reconnect, minute bars since the last bar seen (at most `window_bars` minutes back) are fetched over REST (`AlpacaBarHistory`); repeats are ignored by the bar window. Symbol changes are resubscribed within 5 s (unsubscribes first). A 405 (symbol limit) only logs.
- **News:** every `[cadence] news_poll_seconds`, stories since the last good poll (2 min overlap), deduped by id; only headline, symbols, url and time are kept, never the body. A failed poll marks it stale and the watcher goes on.
- **Crypto news proxies:** Alpaca never tags crypto pairs, so `[stream] crypto_news_proxies` maps each pair to stock tickers whose news stands in for it (defaults: BTC/USD to COIN, MSTR, IBIT; ETH/USD to COIN, ETHA). `news_symbols()` adds the proxies of streamed crypto pairs (polled, not streamed). A story tagged with any of a pair's proxies gives one news hit on the pair, detail `news <id> via proxy COIN, MSTR, not tagged BTC/USD`, so the decider can weigh it as indirect; none when the story tags the pair itself. A proxy that is also streamed or held gets its own flag as usual. Matching is on tags only, never headline text.
- **Keys:** the first paper book's keys, revealed only in the auth frame (`protocol.auth_message`) and the REST client constructors. Keys never go in a URL or header; REST errors go through `broker.call_sdk` (keyless).

## Verified on paper

- News on the free plan works: triage quoted headlines from the poll.
- The crypto stream delivers BTC/USD and ETH/USD bars (volume flags on both for the whole day), and one market-data login served the stock and crypto streams at once.
- Bars parse as documented (stock and crypto flags carry correct prices and times).

## Not verified yet

- Crypto news coverage. Alpaca's news API takes crypto without the slash (its `symbols` example is `AAPL,TSLA,BTCUSD`), which is what the poll sends, and a story tagged `BTCUSD` maps back to a `BTC/USD` flag through symbol_key (tested). But a read-only check found no story tagged `BTCUSD` or `ETHUSD`: crypto stories come tagged only with company tickers. So crypto pairs get their news through `[stream] crypto_news_proxies` (see Rules); how useful those proxy hits are in practice, and whether the default lists are right, is unchecked.
- Held crypto positions' symbol format, so the daemon passing the slashed form to `set_held` is untested.
- Whether a quiet-but-connected stream needs a no-data watchdog (websockets pings should catch dead sockets).

## Out of scope for M1 (TODO)

- TODO: insider buys (Form 4), gov awards and KG-node flags; slow-source polling. (Earnings flags are in: `trading_desk.fundamentals` raises them through `raise_flags`.)
- TODO: agent cadence raises for sources (only symbol adds now); options streaming.
- TODO: the news websocket (`/v1beta1/news`) instead of polling, once the poll proves the plan includes news.

## Files

`watcher.py` (`Watcher`), `symbols.py` (`SymbolSet`), `signals.py` (pure signal math), `rules.py` (flag rules), `day_moves.py` (`DayMoves`, the day-move steps), `flags.py` (`Flag`, `FlagBuffer`), `market.py` (`Bar`, `Trade`, `price_before`), `day_stats.py` (Alpaca snapshots), `feeds.py` (real wiring); `stream/` (`runner.py`, `protocol.py`, `socket.py`, `history.py`); `news/` (`item.py`, `poller.py`, `alpaca_feed.py`).

## Depends on

`trading_desk.config` (`Stream`, `Signals`, `Book`, `Secret`), `trading_desk.books` (`MARKET_TZ`), `trading_desk.broker` (`Watch`, `symbol_key`, `call_sdk`, `harden_client`, `BrokerError`), `alpaca-py` (REST news, bars and snapshots), `websockets` (streams).
