# agents.reasoning

Readable reasoning for each trade (D81): reads the stored fields for the console, and the
one-time backfill that summarises old theses with Haiku.

## Public API

- `read_reasoning(db, trade_ids) -> {trade_id: TradeReasoning}`: the five plain fields,
  rationale, priced_in, the reviewer's note, who wrote the fields and the source tag.
- `pending_theses(db)`: theses with `reasoning_by = ''` and some thesis text, oldest first.
- `save_summary(db, trade_id, fields) -> bool`: writes the five fields and
  `reasoning_by = 'summarised'` only while `reasoning_by` is still `''` (rerun-safe).
- `summarise_thesis(thesis, config)`: one Haiku call; the answer is capped, "not stated" is
  blanked, and a field naming a number the thesis lacks is blanked.
- `backfill_reasoning(db, config)`: all pending theses; `config=None` is a dry run.
- `REASONING_BY_DECIDER`, `REASONING_BY_SUMMARY`, `BACKFILL_MODEL`.

## Depends on

`agents.decider` (caps, `CallConfig`), `agents.runtime` (`frame_untrusted`, errors),
`sqlite3`. Never `broker`, `notify`, `daemon` or `agents.execution` (which imports this).
