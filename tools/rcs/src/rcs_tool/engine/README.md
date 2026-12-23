# rcs_tool.engine

Runs the pinned gmcli and turns its `--json` output into records.

## Public API

- `Engine(settings, paths)`:
  - `argv(args, json_output, writable=False)`: the command line, after the hash check. `--store <store> --read-only=true`, or `--read-only=false` when `writable` (the send path only).
  - `run_json(args, json_on_failure=False, writable=False)`: run a query and parse stdout (`doctor` passes `json_on_failure=True`, since it exits 1 when it reports issues).
  - `run_attached(args, timeout_s) -> exit code`: run on this console, for `auth` and the first `sync`.
  - `start_sync(log_file) -> Popen`: `sync --follow` in the background.
- `send_text(engine, conversation_id, text) -> SendReceipt(message_id, tmp_id)`: gmcli `send text --to=ID --message=TEXT` on an existing conversation, the only writable call. gmcli waits for the echo; `sent` must be true. The echo's `message_id` can be empty; that's still a delivered send, returned with `message_id=""`. The flag is per process in gmcli, so other runs stay read-only.
- `check_conversation_id(id)`: the id pattern (no leading `-`), shared by reads, sends and `set-channel`.
- `EngineError(kind)`: `str(error)` is a fixed message from `MESSAGES`; gmcli's own stderr never leaves the module. Kinds (`EngineErrorKind`): missing, hash mismatch, timeout, bad output, not paired, needs re-pair, phone offline, not found, bad request, failed.
- Records: `Conversation`, `Participant`, `Message`, `Reaction`, `SearchHit`, `DoctorReport`, with `parse_conversations`, `parse_conversation`, `parse_participants`, `parse_messages`, `parse_search_hits`, `parse_doctor`. A missing or mistyped field raises `EngineError(BAD_OUTPUT)`.

Callers put user text (ids, search queries) after `--` so it can't be read as a flag.

The record shapes are read from gmcli v1.2.0's source and match a real paired store. `DoctorReport.last_sync_ms` is `health.data_evidence_ms`.

## Depends on

`rcs_tool.config`.
