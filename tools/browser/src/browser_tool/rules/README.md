# rules

The seven editable browser rules (`[policy]` allow, deny, allow_all; `[gates]` always_confirm, patterns, confirm_timeout_s, no_confirm_origins) as one value, plus the check that keeps a hand edit from loosening them.

## Public API (`browser_tool.rules`)

- `Rules`, `rules_from_json` (validates and canonicalises a proposal, raises `RulesError`), `rules_from_settings`, `rules_to_json`, `rules_hash`, `with_rules`, `STRICT_RULES`.
- `diff_rules(old, new)` and `is_loosening(changes)`: the loosen/tighten classifier, the security boundary. `change_words` and `dialog_text` say each change in plain words.
- `RulesFiles`, `PROFILES`, `profile_for_path`: the desktop, jobs and docker files and where their records live (`.state/approved-rules/<profile>.json`).
- `read_record` / `write_record`: the last allowed rules. A missing record is adopted from the file at server start; an unreadable one counts as `STRICT_RULES` plus the file's own deny entries and ask patterns.
- `governed_settings(settings, path, adopt=...)`: the settings to run with, holding back a file that loosens the record. `read_state(profile)` reads a profile without writing.

The server (`server/main.py`, `server/live_gates.py`) uses `governed_settings` at start (`adopt=True`) and again before each action for the ask rules only; `[policy]` is never re-read live.

## Files

`model.py`, `validate.py`, `diff.py`, `words.py`, `profiles.py`, `record.py`, `governed.py`.

## Dependencies

`browser_tool.config`, `browser_tool.policy`, `signal_jsonstate` (atomic writes, the lock). Nothing here opens a dialog.
