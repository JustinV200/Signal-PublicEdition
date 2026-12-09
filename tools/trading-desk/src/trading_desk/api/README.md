# trading_desk.api

The daemon's local HTTP API (spec 10, 13, 16), for the CLI now and the console's Trading page later (M3). Standard library only. Copied from analysis-chamber's daemon API (standalone-tools rule) and narrowed to GET/POST with no body.

## Public API

- `serve_api(handlers, state_dir)`: async context manager. Binds `127.0.0.1` on a random port, then writes `state_dir/api.json` (`{port, token, pid}`, owner-only via icacls) with a fresh `secrets.token_urlsafe(32)` token; on the way out stops the server, then removes `api.json` (only if it still holds its own token).
- `ApiHandlers(status, books, set_paused)`: what the daemon hands in (built in `daemon/views.py`), so this package never imports the daemon.
- `ApiClient(state_dir)`: blocking client. `status(timeout_s)`, `books()`, `set_paused(is_paused, book=None)`. Raises `DaemonNotRunningError` (no `api.json`, or nothing listening) or `ApiClientError` (refused token, timeout, error reply).
- `start_server(handlers, token) -> ApiServer` (`address`, `close()`), `ApiState`, `read_state`, `write_state`, `LOOPBACK_HOST`, `STATE_FILE_NAME`.

## Routes

Every request needs `Authorization: Bearer <token>` (constant-time compare). A malformed request (bad request line, oversized line, too many headers, a body) is dropped with no reply; a missing or wrong token gets `401` with no body; both close the connection (coding rule 7).

| Route | Reply |
|---|---|
| `GET /status` | `{daemon: "up", usage_out, stale_sources, books: [{name, mode (PAPER/LIVE), preset, paused, halted, last_cycle, last_trigger, last_error}]}`; no broker calls |
| `GET /books` | `{books: [status line + {equity, day_open_equity, pnl, pnl_pct, buying_power, non_marginable_buying_power, positions: [{symbol, side, qty, entry, now, unrealized_pl, stop, target, usage_out}]}]}`; a fresh read per book on the desk.db worker thread; a book that can't be read has `error` (secrets masked) instead of the numbers |
| `POST /books/<name>/pause`, `/resume` | the new `/status` (404 for an unknown book; the name is percent-encoded) |
| `POST /pause`, `POST /resume` | every book; the new `/status` |

Money is decimal strings. There is no go-live route: a book goes live only by the owner's hand (spec 7.13). An unexpected error is `500` with a fixed message; the details go to the daemon log (secrets masked).

## Depends on

The standard library only.
