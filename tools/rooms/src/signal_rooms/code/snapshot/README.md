# code/snapshot

Builds a member's work in progress as **one** commit whose only parent is the merge-base of
HEAD and the remote's main, with every excluded or unshared path reset to its base version (or
dropped) and hidden local copies replaced by HEAD's, stored in `refs/signal/wip/<fingerprint>`. The member's index, working
tree, stash and other refs are untouched, no hook runs, and the commit is authored "Signal WIP".

## API

- `build_snapshot(repo, fingerprint, upstream=None, *, ref=None) -> Snapshot | Skipped`
  (`ref` stores the commit in another `refs/signal/...` ref; used for rebuilds, so the own WIP
  ref never moves to an older base)
- `remote_main(repo) -> str | None`: the commit of the remote's HEAD, main or master
- `build_filtered_tree(repo, upstream=None) -> FilteredTree | Skipped` (steps 1-5, no commit)
- `wip_ref(fingerprint) -> str`, `SnapshotError`, `SKIP_REASONS`
- `upstream` is a full commit id used instead of the remote's main (the base becomes
  `merge-base(HEAD, upstream)`).

## Steps

1. `base.py`: sharing on, branch shared, HEAD has a commit, no sparse checkout, no
   `core.ignoreStat`.
2. `base.py`: base = merge-base of HEAD and `<remote>/HEAD|main|master` (never fetches).
3. `tree.py`: temp index (`GIT_INDEX_FILE` outside the repo): `read-tree HEAD`, `add -A`.
4. `paths.py`: paths that differ from the base and are unshared (rules, symlinks, real path
   outside the repo, non-UTF-8 names refused).
5. `tree.py`: hidden paths go back to HEAD (committed work always goes out), then the paths
   from step 4 go to the base, then `write-tree`. Hidden: flagged `--skip-worktree` or
   `--assume-unchanged`, or ignored and no longer in the member's index (`git rm --cached`).
   An ignored file git still tracks is ordinary work. `FilteredTree.hidden` lists every hidden
   path, changed or not, as a `path_key` (NFC, casefolded), so a case-only rename stays hidden.
6. `commit.py`: skip when unchanged, else `commit-tree -p <base>` and `update-ref`.

## Used by

U35 (bundles, rebuild on `have`), U37 (conflict checks diff the filtered tree), U38 (ask their
agent materialises it).

Depends on `signal_rooms.code.git`, `signal_rooms.code.repos` and `signal_rooms.files`.
