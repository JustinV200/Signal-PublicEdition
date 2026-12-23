# boards

The Linux side of `scan-boards.ps1`: scans company job boards (greenhouse, ashby, lever, workday)
for jobs matching config.toml's roles and experience level and writes `.logs/candidates-<time>.csv`.
The title, text and search words are made only in `search_plan.py`; the .ps1 reads them through
`jobhunt search-plan`, so a change to how a job matches belongs in both readers.

## Public API

- `scan_boards(args, get=fetch.get_json)`: runs `jobhunt scan-boards` and returns its last line.
  `get` is the only network call.
- `make_plan(settings)`: the patterns and searches, as `jobhunt search-plan` prints them.

## Files

- `fetch.py`: one board into plain jobs.
- `filters.py`: matching, location and already-applied rules.
- `search_plan.py`: the patterns and searches from the config.
- `scan.py`: the run over every board and the output file.

Depends on `jobhunt_tool.paths`, `jobhunt_tool.settings` and the standard library.
