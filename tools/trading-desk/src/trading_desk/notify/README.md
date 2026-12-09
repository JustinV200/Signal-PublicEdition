# trading_desk.notify

Short texts to the owner (spec 7.12). Sync `send(text) -> bool`: it never raises, failures are logged and give `False`. The daemon calls it through `asyncio.to_thread`.

## Public API

- `build_notifier(config.notifier) -> Notifier`: picks the backend by `[notifier] kind`.
- `Notifier.send(text)`, `Notifier.brief(title, detail)` (the daily-summary brief hook; `False` unless a backend supports it, and none does yet because `tools/brief` has no CLI for `brief_log`).
- Backends: `RcsNotifier` (private: runs `uv run --project tools/rcs --frozen --no-sync rcs notify --source trading-desk -- TEXT` from the repo root, argv list, no shell), `WebhookNotifier` (public: POSTs `{"text": ...}` as JSON), `LogNotifier` (kind `none`).
- Formatters (pure): `trade_text` (a `Trade` with `price=None` reads "at market"), `limit_trip_text` (takes a `guards.LimitTrip`), `usage_out_text`, `daily_summary_text` (optional `status`, e.g. "halted", shown after the day), `paper_day_text`, `paper_started_text`.

## Files

`base.py` interface + log backend, `rcs.py`, `webhook.py`, `factory.py`, `messages.py`.

## Depends on

`trading_desk.config` (`Notifier` section, `REPO_ROOT`), `trading_desk.guards` (`LimitTrip`). Other tools are only called as subprocesses.
