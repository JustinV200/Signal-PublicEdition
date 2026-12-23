# signal_brief.triage

The daily tidy of open waits. Rules find exact duplicates and recurring copies; a model (called by `tools/brief`, never here) may propose merges and early stale marks; this package checks every proposal against the pool it built and writes the result as one undoable op.

- `rule_plan(entries, now, after)`: `TriagePlan` of closes (`duplicate` or `superseded`). `eligible_waits`: open, non-stale, unprotected waits. `model_pool`: the eligible waits the model may see (newest first, at most 60).
- `protected_reasons(entry, now)`: why a wait is off limits (security, permissions, money, sends, deletes, deadline, priority). `deadline_within(text, now)`: the 48-hour rule, past and unreadable dates included. Both over-protect on purpose.
- `parse_proposals(text, pool, now)`: the model's JSON answer, keeping only merges and stale marks over pool refs (each ref once, capped; a stale mark needs a wait untouched for 7 days). Never raises and never echoes the model's text.
- `apply_triage(paths, plan, now, undo_for, apply)`: re-checks the plan under the lock, then writes one op (closes, merged waits, stale marks) and one "Brief triage trimmed N" decision whose undo reverts the op. A dry run writes nothing. Output is refs and counts only.

Depends on: `log`, `store`, `paths`, `upkeep`. Nothing else imports `triage`.
