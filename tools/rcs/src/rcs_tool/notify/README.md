# rcs_tool.notify

`rcs notify` (CLI) and `rcs_notify` (MCP): agents and producers text the owner's channel. Sends happen in the calling process, through `OwnerReplier.post` (ledger first, `[agent]` marker).

## Rules

1. `make_notice` checks priority (`low`, `normal`, `high`, `urgent`) and source (the brief's `^[a-z0-9_-]{1,32}$`), cleans the text (control and invisible characters) and cuts it to `notify.max_chars`. Approval wording raises `NotifyRefused`: never sent, never briefed, never logged.
2. `reply=True` with a live job id (`rcs_tool.owner.is_live_job`) is sent at once as an `owner_reply`: no quiet hours, no merge, no notify cap, under `owner.max_replies_per_hour`. Otherwise ordinary rules apply.
3. Sleep mode on (`BriefPaths.sleep_state`, `is_asleep`): non-urgent texts go to the brief.
4. `urgent` is sent at once under `notify.max_urgent_per_hour`.
5. The rest queue in the merge buffer. `flush(now, early_s)` (the daemon, each round, `early_s` = its poll interval) sends them as one text ("3 updates:" and a `- ` line each) once `notify.merge_window_s` has passed, under `notify.max_per_hour`. Only whole texts that fit one text go; the rest go to the brief and count in its "N more".
6. Over a cap the texts go to the brief, and the next text out ends "(N more in the brief)". A failed send (or a capped reply) goes to the brief too, and puts the claimed "N more" count back.

Held texts are `heads_up` brief entries, untrusted, under the caller's source, cleaned to one line and cut to `notify.max_chars`.

## Public API

- `Notifier(engine, paths, brief_paths, config)`: `notify(NotifyRequest(text, priority, source, reply, job_id), now) -> SENT | QUEUED | HELD_QUIET | HELD_CAP | NOT_SENT`, and `flush(now, early_s=0) -> bool` (True if a text went out).
- `OUTCOME_MESSAGES`: the sentence the CLI and MCP tool give for each outcome.
- `NotifyRefused` (a `ValueError`), `DEFAULT_PRIORITY`, `DEFAULT_SOURCE`, `URGENT` (the MCP tool's `needs_you` flag), `PRIORITIES`.

## State

`.state/notify.json`: send times per lane in the last hour, the merge buffer and when it opened, and the held count. Every read-modify-write is under `.state/rcs.lock` with an atomic replace (`window.py` holds the rules on the dict).

## Depends on

`rcs_tool.config`, `rcs_tool.engine`, `rcs_tool.owner`, `rcs_tool.views`, `signal_brief`, `signal_jsonstate`.
