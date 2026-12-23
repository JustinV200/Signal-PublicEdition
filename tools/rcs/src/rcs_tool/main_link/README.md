# rcs_tool.main_link

The owner's texts go to main (spec 7.6, plan m1-r01). The daemon's dispatcher hands each owner-channel text that isn't a fast command to main through the sessions daemon, and `stop` / `new` interrupt and clear main. This replaced the owner agent (`rcs_tool.agent`, removed).

## Public API

- `build_main_link(config, paths) -> MainLink`: what `rcs daemon` uses: the real sessions daemon, with reply job ids minted into `.state/jobs.json` (`rcs_tool.owner.mint_job`).
- `MainLink(client, mint_job)`: `send(text)`, `interrupt()`, `clear()`, each returning at once with a `concurrent.futures.Future` of the reply rcs posts itself, and `close()`. Calls run in order on one worker thread, so the daemon keeps polling. A text and `clear()` ask `ensure_main` for main's id first (starting or restarting main, as the console does for every chat send); `interrupt()` reads it from `tree` instead, so `stop` never starts a stopped main. Results: `None` once a text reached main (main answers it by its own `rcs_notify`), `STOPPED_REPLY` / `CLEARED_REPLY`, or `UNREACHABLE_REPLY` when the daemon can't be reached or refuses.
- `compose_text_message(text, job_id)` (`framing.py`): the prompt main gets. A `[Signal text]` header saying it's the owner's own text from their verified self-chat (only router-accepted texts come here), the text as one ASCII-only JSON string from `signal_untrusted.safe_json` (so a newline, quote or bidi character can't fake a label or a job id), and the `rcs_notify(text=..., reply=True, job_id="...")` line that makes main's answer a reply, sent even in quiet hours. With no job id (minting failed), main is told to use plain `rcs_notify`. Either way the last line reminds main to text the owner a short summary of the action, 6-digit code first so `notify.max_chars` can't cut it off, to text back (no yes/no wording, which `owner.wording` withholds) and wait for their reply with that code before anything irreversible or outward-facing the text asks for (m1-r02; the full rule is in main's prompt). `MARKER` is a label only, never consent: anything holding the daemon's token can send the same words.
- `DaemonClient(state_dir, port)`: `call(op, args)`, one NDJSON request per loopback connection with the daemon's token (`tools/sessions/.state/token`, `token-<port>` off the default port 8766). A blocking copy of the console's client (tools stay standalone), without `subscribe` or auto-start. `DaemonError` covers no token file, nothing answering, no usable reply and refusals.

Ops used: `ensure_main`, `tree`, `send` (`{id, prompt}`), `interrupt` (`{id}`), `clear` (`{id}`).

## Depends on

`rcs_tool.config` (`REPO_ROOT`, settings), `rcs_tool.owner` (`mint_job`), `signal_brief` (`local_now`), `signal_jsonstate`, `signal_untrusted`, the standard library.
