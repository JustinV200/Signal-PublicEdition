# restore

`backup restore`. It never changes or deletes an existing file.

## API (`signal_backup.restore`)

`run_restore(paths, Options(...), say) -> exit code`, `register`.

| File | What |
|---|---|
| `source.py` | the local or fetched repo and the key that opens it |
| `choose.py`, `selection.py` | the snapshot (highest number), its manifest, the parts and paths |
| `extract.py`, `preview.py` | into a new folder; the dry run |
| `inplace.py`, `place.py` | adding what's missing to the live folders |
| `rooms.py` | what rooms files may go where; `--in-place` puts none back yet |
| `running.py` | refusing while a tool runs from the checkout |

## Depends on

`run`, `engine`, `parts`, `key`, `target`, `config`.
