# code/git

`run_git(repo, args, timeout_s, env, *, ok_codes=(0,))` runs one git command in a repo and returns stdout. Hooks
and fsmonitor are off on every call, because a repo's own config could otherwise run programs.
The ext:: and fd:: transports are refused and inherited `GIT_*` environment variables are
not passed on. Failures raise `GitError` with a plain message.

Depends on the standard library only.

`read_blobs(repo, oids, out, timeout_s)` writes objects exactly as stored into a file (`cat-file
--batch`, so no checkout or smudge filter), with lazy fetches and replace refs off (`OBJECT_ENV`).
A missing object raises `GitError`.
