# Unit graph: `graph.json`

The zerg planner writes this file and `zerg.py check` validates it. Unknown keys are ignored.

```json
{
  "task": "Add CSV export to every report page",
  "units": [
    {
      "id": "u01",
      "title": "CSV writer",
      "kind": "code",
      "owns": ["src/export/csv_writer.py", "tests/export/test_csv_writer.py"],
      "reads": ["src/export/README.md"],
      "depends_on": [],
      "model": "sonnet",
      "size": "m",
      "acceptance": ["write_csv(rows, path) writes a header row and quotes commas"],
      "verify": ["uv run pytest tests/export/test_csv_writer.py -q"]
    },
    {
      "id": "u02",
      "title": "Find every report page",
      "kind": "code",
      "owns": [],
      "depends_on": [],
      "model": "haiku",
      "size": "s",
      "acceptance": ["lists every report page module and its route"],
      "verify": []
    },
    {
      "id": "integrate",
      "title": "Register the export routes and run every check",
      "kind": "integration",
      "owns": ["src/routes/index.py", "CHANGELOG.md"],
      "depends_on": [],
      "model": "sonnet",
      "size": "m",
      "acceptance": ["every report page has an Export CSV route", "all checks pass"],
      "verify": ["uv run pytest -q", "uv run ruff check ."]
    }
  ]
}
```

## Fields
- `id`: 1-32 characters from `a-z`, `0-9` and `-`, unique.
- `title`: short and not empty.
- `kind`:
  - `code` runs in its own worktree of the repo and is merged back by `zerg.py collect`.
  - `in_place` edits its owned files where they are, for files outside the repo worktree (notes, another checkout).
  - `integration`: exactly one. It runs last, in the manager's worktree, owns the shared files and runs the full checks. Its `depends_on` is ignored, since it always runs after every other unit.
- `owns`: the paths the unit may create, edit or delete. Relative to the repo root, with `/` separators and a trailing `/` for a whole folder. No absolute paths, `..`, `.` segments or wildcards. It may be empty for a read or search unit.
- `reads`: what to read first. Optional.
- `depends_on`: the ids of units whose results this one needs. Add only real needs, because every extra edge narrows the swarm. Nothing may depend on the integration unit.
- `model`: `sonnet` (the default) or `haiku`. Haiku is only for a unit that owns nothing (reads, searches, summaries). Never higher: escalation is decided at run time.
- `size`: `s` (one small file, or a lookup), `m` (a module and its tests) or `l` (several files, or a hard module). It drives the cost estimate.
- `acceptance`: a list, not empty.
- `verify`: commands that prove the acceptance. Keep them targeted, not full suites. May be empty for a read unit. The integration unit's `verify` is the full set of checks.

## Splitting rules
- Make each unit the smallest coherent job that one subagent can finish and verify alone, usually one module and its tests.
- Owns are disjoint. No two units own the same path, and a folder owns everything under it. Paths that differ only in letter case count as the same path.
- Anything two units would both touch goes to the integration unit: a package index or `__init__`, a registry or routes list, a lockfile or dependency manifest, a changelog, a shared README table.
- A unit that needs another unit's new code depends on that unit. A unit that only needs to know an interface gets it from plan.md and doesn't depend on it.
