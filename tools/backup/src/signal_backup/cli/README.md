# cli

The `backup` command. `build_parser()` takes each package's `register(commands)`; a subcommand sets
`run(paths, args) -> exit code`. `main` prints a `BackupError` and exits 1, and exits 2 in a linked
git worktree unless `SIGNAL_BACKUP_REPO_ROOT` is set.
