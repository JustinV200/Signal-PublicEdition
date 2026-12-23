# engine

The pinned programs and the local restic repo.

- `install_engine(paths, "restic" | "proton-drive")`, `program_path(paths, name)`: download into
  `.state/bin`, check the pinned hash (`pins.py`), run `version`
- `Restic(binary, repo, key_file)`: `init`, `backup`, `mark_nightly`, `check`, `snapshots`,
  `removable`, `forget`, `prune`, `ls`, `dump`, `restore`, `restore_size`, `unlock`
- `scan_repo`, `repo_path`, `file_sha256`, `is_intact`, `KINDS`, `RepoFile`: the repo's files, for
  the mirror
- `snapshot_path(path)`: how a path is written inside a snapshot
- `register`: `backup engine install`

`backup` returns what the snapshot lacks: restic's own errors, then a full listing compared with
the roots. `mark_nightly` and `forget` change snapshot ids, so look snapshots up again after them.

Depends on `parts` (the exclude list), `config`, `proc`, `private`, `paths`, `errors`.

Errors: `check` raises `LocalDamage` only for what restic's check finds. A lock or a time limit is
`NotFinished` everywhere, and says nothing about the repo.
