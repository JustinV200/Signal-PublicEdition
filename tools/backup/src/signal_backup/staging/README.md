# staging

`build_staging(paths, settings, parts, now) -> Staging` empties `.state/staging` and fills it for
one snapshot:

| Path | What |
|---|---|
| `db/<part>/<path>` | copies of live SQLite databases; the live files are then left out |
| `git/<repo>.bundle` | commits the remote's default branch doesn't have |
| `git/<repo>.json` | remote, refs, worktrees and their status |
| `manifest.json` | parts, databases, PC, `rooms_moved` |
| `exclude.txt` | restic's exclude list |

`Staging.left_out` is what isn't saved, by reason, for `status`.

Source repos are only read. `Staging.problems` are things left out by accident, `warnings` are
parts the last backup had and this one doesn't, and changed files the owner's excludes drop.

Depends on `parts`, `config`, `engine`, `private`, `proc`.

**Nothing asked for is left out without its name.** `Staging.roots` is everything that must be in
the snapshot, and `engine/left_out.py` compares all of it with what restic saved. Only two things
are taken out of it: what `[sources] exclude` names, and in a git checkout the untracked files a
program remakes (a virtualenv, a cache, `node_modules`, an Office lock file). Inside a tree part
those are skipped by the exclude list. A changed file another exclude line drops is kept by a `!`
line of its own.

A linked worktree inside a tree part is emptied but for its `.scratch`, and its changed files are
asked for one by one (`copies.py`). It's saved whole if git can't read it, another checkout lies
inside it, its path can't be written as a line, or `is_fully_listed` doubts git's lists. A part's own folder is never dropped for
being a virtualenv or a cache, and a linked one is backed up where it leads.

Below a part's folder, a folder marked as a virtualenv or cache is skipped whole only if nothing
says it's somebody's: no `.git`, no file git tracks, and for a virtualenv nothing beside what one
makes. Otherwise a virtualenv loses just its `site-packages` (not under a folder git tracks files
in) and a tagged cache loses nothing. Where git can't say what it tracks, nothing is skipped.

With an origin on this PC (told by its address), every commit is bundled, remote branches too.

`mark_delivered(paths)`: call it once the snapshot staging/ was built for is on the target.

A private job's worktree (`private-s-<8 hex>`), its `mgr/` branch and its stashes are never staged (tools/sessions private mode).
