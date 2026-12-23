# code/conflicts

Answers "does my WIP conflict with a peer's WIP, or with the remote's main, and in which files?"
with `git merge-tree`, no model, and nothing changed in the clone.

## API

- `check_conflicts(repo, own_member, main) -> list[ConflictWarning]`: `repo` is a `LinkedRepo`,
  `own_member` our fingerprint, `main` a ref or commit id of the remote's main the caller already
  fetched. Returns main's warning first (`other=None`), then one per peer in fingerprint order.
  `[]` when we have no WIP snapshot. Raises `ConflictError` when our own WIP or main can't be
  checked; a bad peer ref is skipped with a log line.
- `ConflictWarning(repo, member, other, shared)`: frozen and hashable, so a caller can dedupe by
  set difference against the previous run.
- `warning_text(warning, name_of)`: one line, at most 10 paths then "and N more".

## How it works

- Own snapshot: `refs/signal/wip/<fp>`. Peers: `refs/signal/peers/<fp>/wip`. Each must be a
  one-parent commit; its changed paths are the diff against that parent.
- `merge-tree` runs with a throwaway object directory (the clone's objects are read as an
  alternate), because plain `merge-tree --write-tree` writes loose objects into `.git`. So `.git`
  stays byte-identical through a check.
- Pairwise filter: a peer conflict counts only for paths both members changed against their own
  base. Different bases would otherwise report upstream conflicts that aren't between the two
  members; the check against main reports those for the member who has them.
- Rename detection is off on purpose (`merge.renames=false`), because of a rename plus a
  conflicting edit: with it on, git reports only the new name, which the peer never changed, so
  the pairwise filter drops the conflict. Off, it shows as a modify/delete of the old name for
  both members. Known trade-offs: a plain rename vs an edit of the old file gets a warning that
  git would merge cleanly, and a rename to two different names is not reported.
- Needs git 2.38 or newer (`merge-tree --write-tree`).

Used by U35's worker (call after each new own snapshot and each fetched peer bundle; dedupe
against the last result), U29 events, U45 panel.

Depends on `code.git`, `code.snapshot`, `code.repos`.
