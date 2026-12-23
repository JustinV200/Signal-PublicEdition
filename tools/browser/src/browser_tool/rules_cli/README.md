# rules_cli

The `browser-rules` command: the one writer of the browser's site access and ask rules. The console and agents only propose; the owner's Allow in a desktop dialog (shown by this process) is what lets a loosening change through.

## Files

- `main.py`: argparse entry (`browser_tool.rules_cli.main:main`), JSON in on stdin (max 64 KB), one JSON line out, exit 0 or 1 (2 for a bad argument). `ask_owner` wraps `signal_confirm.confirm` (120 s, a timeout counts as Deny).
- `show.py`: `show_json(profile, files)`, the read-only view of a profile.
- `pattern_test.py`: `try_pattern(pattern, text)`, the pattern test box.

## Commands

- `show --profile desktop|jobs|docker`: rules in force, the file's rules, `base_hash`, held-back changes (`pending`), approval state and the config check. Never writes.
- `apply --profile P` with stdin `{"rules": {...}, "base_hash": "..."}`: runs `rules.writer.apply_rules`. Exit 0 `{ok, asked, changed, words}`; exit 1 `{ok: false, reason, words, errors?}`.
- `test-pattern` with stdin `{"pattern", "text"}`: exit 0 `{ok, matches}`; exit 1 `{ok: false, words}`.

## Decisions

- The regex match runs in a separate `python -I` child with a 2 s timeout, never in the caller's process. Unsafe or invalid patterns are refused before any child starts.
- `main` takes `ask`, `files`, `stdin` and `now` so tests inject a fake dialog and a tmp folder; the real dialog can't open in tests.
- Logging goes to stderr only; stdout is the JSON line.

## Depends on

`browser_tool.rules` and `rules.writer`, `browser_tool.server.check` (the check summary), `browser_tool.config` (`pattern_problem`), `signal_confirm`.
