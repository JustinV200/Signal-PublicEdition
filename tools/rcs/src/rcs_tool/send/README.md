# rcs_tool.send

Texting people other than the owner: what's behind the `rcs_send` and `rcs_send_new` MCP tools (task P2-T1). **Off by default:** while `rcs.toml [send] enabled` is false, both refuse everything with `DISABLED` and write nothing. The file is re-read on every send; missing means off, invalid refuses with `BAD_CONFIG`.

## Public API

- `PeopleSender(engine, paths, brief_paths, ask=signal_confirm.confirm)`: reads `paths.config` per send for `[send]` and `owner.numbers`.
  - `send(conversation_id, text, now) -> "Sent."`
  - `send_new(recipient, text, now) -> "Sent."`: `recipient` is a saved contact's number or name (`name_match.py`: exact, else word prefix; 3+ characters); the text goes into their existing 1:1.
  - Both raise `SendRefused` (a `ValueError`; `str()` is the message, `.code` a fixed `RefusalCode`, `.label` the masked recipient) or `SendFailed` (gmcli tried and failed).
- `DISABLED`, `BAD_CONFIG`, `MAX_SEND_CHARS` (2,000).

## Rules (in order)

1. `rcs.toml` exists, parses and has `send.enabled`, then `owner.numbers` must be set (so their own conversations can be told apart).
2. Recipient (`recipients.py`, from the archive read-only): allowed is a 1:1 with one saved contact, or a group the owner has posted in (an `is_from_me` row). Refused: the owner channel, conversations with only their numbers (`owner.numbers` or `is_me`), strangers, groups they never posted in, ids not in the store; for `send_new` also unknown numbers, names under 3 characters, names matching several contacts (up to 5 listed, framed, with their 1:1 conversation ids, never numbers, then "and N more") and contacts with no existing 1:1. gmcli can only send into an existing conversation, so creating one is future engine work (libgm's get-or-create).
3. Text: non-empty, at most 2,000 chars, sent as written.
4. Ledger: `reserve_people_send` writes a `pending` record (kind `send`, text hash) before gmcli runs, under `send.max_per_hour` and `send.max_per_conversation_per_hour`; then `sent` with the echo id, or `failed`. The daemon sees the ledger change and restarts sync.
5. `send.confirm`: the `signal_confirm` Allow/Deny dialog (`gate.py`, mail's `SendGate` pattern, copied); Deny or timeout refuses.
6. Log (`send_log.py`): every attempt past rule 1, sent, refused or failed, appends to `.state/sends.jsonl` and logs a brief entry (kind `done`, untrusted, source `rcs`), each with the masked recipient (`views.who_label`), the text cleaned and cut to 600 chars, and for a refusal its `RefusalCode` only (never the message, which may list contacts).

Option (b)'s agent-line rules don't apply: rcs runs option (a), the self-chat. Main's tool limits leave these tools out (tools/sessions `roles/limits.py`).

## Depends on

`rcs_tool.config`, `rcs_tool.engine` (`send_text`), `rcs_tool.archive`, `rcs_tool.owner` (ledger, owner channel), `rcs_tool.views`, `signal_brief`, `signal_jsonstate`, `signal_confirm`.
