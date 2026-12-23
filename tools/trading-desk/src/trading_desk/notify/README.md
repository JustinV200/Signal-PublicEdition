# trading_desk.notify

Short texts to the owner (spec 7.12). Sync `send(text) -> bool`: it never raises, failures are logged and give `False`. The daemon calls it through `asyncio.to_thread`.

## Public API

- `build_notifier(config.notifier) -> Notifier`: picks the backend by `[notifier] kind`.
- `Notifier.send(text)`, `Notifier.brief(title, detail)` (the daily-summary brief hook; `False` unless a backend supports it, and none does yet because `tools/brief` has no CLI for `brief_log`).
- Backends: `RcsNotifier` (private: runs `uv run --project tools/rcs --frozen --no-sync rcs notify --source trading-desk -- TEXT` from the repo root, argv list, no shell), `WebhookNotifier` (public: POSTs `{"text": ...}` as JSON), `LogNotifier` (kind `none`).
- Formatters (pure): `order_phrase` (the "BUY 10 XYZ at market" part), `trade_text` (a `Trade` with `price=None` reads "at market"), `limit_trip_text` (takes a `guards.LimitTrip`), `usage_out_text`, `daily_summary_text` (optional `status`, e.g. "halted", shown after the day), `paper_day_text`, `paper_started_text`.
- Through-the-day formatters (pure, `activity.py`): `news_text(symbols, headline, reasons, books)` (one escalated story), `decision_texts(book, trigger, notes, dropped)` (a list: items that don't fit in 800 chars go on in further texts, never cut; each `OrderNote(order, outcome, reason)`: "placed" or "blocked by <guard rules>", the trade's `reason_line` trimmed to 160 chars ("Why: not stated" when empty); then the reviewer's drops), `pass_line(book, subject, why)`. The digest text is built by the feed.
- `reason_line(catalyst, why, rationale) -> str` (`reason_line.py`, D81): the one line leading a trade's decision text and its console row, at most 140 chars: `Catalyst: <catalyst or none stated> · Why: <why, else rationale, else not stated>`; with neither catalyst nor why (older or close-only trades) `Why: <rationale>`; "" when there is nothing. Every part goes through `clean_text`.
- `clean_text(text, limit)`: untrusted text (headlines, model reasons, error lines) as one SMS-safe line: every Unicode "other" character (controls, newlines, bidi overrides, zero-width marks, BOM) and line/paragraph separator becomes a space, links with a scheme or a bare `www.` host are dropped whole (a URL can carry a token; a bare domain isn't caught), trimmed with "...". Every untrusted part of the formatters above goes through it; `Desk.text` also masks every configured secret.
- `ActivityFeed(config)`: decides what goes now and what waits (event loop only, sends nothing). `admit(text, now, is_must_send=False)` applies `[notifier] max_per_hour` across news and decision texts in a rolling hour; over it the text is held for the digest, never dropped (`is_must_send` for a decision that placed an order: it stands in for the trade text, so it always goes, and still counts). `add_pass(line, now)`, `take_digest(now)` ("Since HH:MM ET. Held back by the hourly cap: ... | .... N passes: ...; ...": held texts first, whole (a decision text stays under 800 chars so one always fits), then passes in the room left, capped near 900 chars with "+N more"; the pass count is omitted when zero). A window starts at the first entry queued after the last digest and is due `digest_minutes` later, never sooner than `digest_minutes` after the last digest; held texts past the cap are counted "+N more next digest" and stay queued (the next digest's "Since" is the oldest one's time); `None` when nothing is queued or not due. Held texts and passes live in memory only: a daemon restart loses them. `is_new_story(news_id)` dedupes stories for the daemon run.

## Files

`base.py` interface + log backend, `rcs.py`, `webhook.py`, `factory.py`, `messages.py`, `activity.py` (through-the-day formatters), `clean.py`, `reason_line.py`, `feed.py`.

## Depends on

`trading_desk.config` (`Notifier` section, `REPO_ROOT`), `trading_desk.guards` (`LimitTrip`), `trading_desk.books` (`MARKET_TZ`). Other tools are only called as subprocesses.
