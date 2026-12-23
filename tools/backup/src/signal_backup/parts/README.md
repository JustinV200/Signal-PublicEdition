# parts

What gets backed up, what's left out, and which PC this is.

- `find_parts(paths, settings) -> list[Part]`, `gone_parts(parts, delivered)`, `missing_configured`, `unreachable_parts`, `REQUIRED`, `REENTER`
- `Excludes`, `part_patterns`: one list that restic reads and our own walk matches the same way.
  restic applies it inside a folder root, but takes a file root anyway, so callers drop excluded
  roots themselves.
  The last line that hits a path, or a folder above it, wins. `escaped`, `is_literal` and `NAMES`
  go with it.
- `lean_patterns(...)`, `left_out_lines(file)`, `REASONS`: the backup's own rules (see
  `lean/README.md`). They go first in the list and never into `Part.exclude`.
- `pc_id(home)`
- `sources_document(paths)` and `register`: `backup sources [--json]`, version 1. Add fields,
  never change one.

Depends on `config`, `paths`, `errors`.
