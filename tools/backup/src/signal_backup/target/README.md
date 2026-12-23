# target

The off-PC copy of the local restic repo: a plain folder, or Proton Drive through its CLI.

## API (`signal_backup.target`)

- `open_target(kind, path, pc_id, program)` gives a `Target` (`prepare`, `list`, `upload`,
  `download`, `remove`, `clear_trash`, `pcs`; `label`, `overwrites`).
  Proton's `remove` only trashes; `clear_trash` deletes this PC's trashed files for good and
  returns the bytes still there.
- `mirror_up(repo, target, tmp, opens_repo)` adds and repairs, and returns a `MirrorReport`.
  `opens_repo` raises `BackupError` if restic can't open the local repo (`Restic.snapshots`).
  Drop `report.sent` from the read-back record.
- `delete_extras(repo, target, report, forgotten)` reads back the keys, indexes and snapshots,
  then deletes what retention dropped. Run restic's `check` on the repo first: a data or index
  file lost locally looks the same as a pruned one.
- `read_back(...)`, `read_back_bytes(repo, seen)`: download part of the copy and check it.
- `fetch_repo(target, into)`: bring the whole copy down; run again to resume.

Everything raises `TargetError`, `TargetMismatch`, `LocalDamage` or `WrongKey`
(`signal_backup.errors`).

## Depends on

`errors`, `proc`, `engine`.
