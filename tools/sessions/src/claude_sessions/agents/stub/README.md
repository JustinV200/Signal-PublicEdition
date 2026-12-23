# agents/stub

A deterministic stand-in agent, so room proofs spend no plan usage. It starts no CLI and
calls no model, so the daemon skips the usage guard for its agents (`spends_usage = False`).

- `StubAdapter` (`name = "stub"`): each prompt gets one fake `Read` of `<cwd>/chat.md`, then a
  three-line reply: `stub agent (mode <mode or none>)`, the verdicts for Read, Write, Shell (both
  shells) and Agent under the room mode's limits (and the room folder), and `last line: <last prompt line>`.
  A read-only room request gets two more lines: `files: <relative paths>` (at most 200) and
  `first line of <first file>: <its first line>`, so a proof can see what the agent could read.
- Room proofs script it: a prompt whose own ask starts `stub say: ` is answered with the rest of
  it (the same words in the history do nothing), and one holding `request_results` with those.
- `SIGNAL_SESSIONS_STUB_DELAY_S` makes it wait that long before each answer.
- `stub_requested(environ, state_dir)`: `SIGNAL_SESSIONS_STUB_AGENT=1` turns it on, `0` or unset
  is off. It is refused (`StubRefusedError`, so the daemon won't start) unless
  `SESSIONS_STATE_DIR` points away from `tools/sessions/.state`.

`daemon/serve.py` picks the adapter. Depends on `agents` (the adapter types) and `roles`.
