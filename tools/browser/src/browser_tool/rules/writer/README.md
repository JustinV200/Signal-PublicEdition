# rules.writer

Saves a proposed rule set to a profile's config file and approved-rules record. `apply_rules` is the only path by which rules reach disk.

## Files

- `apply.py`: `apply_rules(request, ask, files, now)`, `ApplyRequest`, `ApplyResult` (`to_json()` gives the `browser-rules apply` shape), `AskOwner`.
- `toml_edit.py`: `replace_rules(text, rules, file_name)` and `render_value`; rewrites only the seven rule keys and verifies the result.
- `toml_spans.py`: a small line scanner that finds a section's body and a key's value span.
- `errors.py`: `RulesWriteError`.

## Public API

`apply_rules`, `ApplyRequest`, `ApplyResult`, `AskOwner`, `replace_rules`, `RulesWriteError`.

## Decisions

- Nothing loosening is written unless `ask` returned True. The dialog lists every change, looser and stricter, and over 2000 characters is refused (`too_long`) with no dialog. Deny leaves the file and the record untouched.
- The dialog runs outside the lock. After Allow, under `state_lock`, the state is re-read and the write only goes ahead if the rules in force, the file text and the record are all unchanged since the dialog was computed. This is stricter than comparing the rules hash alone: a file rewritten looser while the dialog is open doesn't change the rules in force when a record holds them, but it must still read as `stale`.
- Order: TOML first, then the record. A crash between them leaves a file looser than the record, which the server ignores (fail closed).
- Text-level edit keeps comments. A changed value is replaced in place, a missing key is added after the section's last key, a missing section is appended. The result is re-parsed and refused unless the seven keys read back exactly and every other key and section is unchanged, so `allow_secret_fields`, `[duo]` and the rest can't move.
- Multi-line strings (`"""` or `'''`) are refused wherever the scanner meets one, as a key's value or inside an array (and any string it finds running past its line is refused too): it can't skip them reliably, so such a file reports `write_failed` and is edited by hand. The scanner only looks at keys when a rule key has to change. Quoted or dotted keys for a rule key end in the same refusal (the duplicate fails the re-parse).
- A key whose canonical value already equals the proposal is left alone.
- A missing desktop file starts from `browser.example.toml`'s text, so its comments come along.

## Depends on

`browser_tool.rules` (model, diff, words, record, state), `browser_tool.config`, `browser_tool.policy`, `signal_jsonstate`.
