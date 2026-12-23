# backup

A nightly, encrypted backup of what on this PC can't be made again: Signal's state, Claude Code's
folder and unpushed git work.
It makes a local [restic](https://restic.net) repo and copies its files to a folder on another
drive, or to Proton Drive.

Run every command from the main checkout: `uv run --project tools/backup --frozen backup <command>`.

## Set up

1. `backup init`: downloads restic, makes the key and the local repo.
2. `backup target set`, in a terminal: it asks for a folder on another drive (which must exist) or
   `proton`, and signs in if needed. Or `backup target set folder E:\backups` / `target set proton`.
3. `backup key show`, in a terminal, and keep the copy off this PC. **If the PC dies without it,
   nobody can open the backup.**
4. `.\tools\backup\register.ps1` on Windows; setup installs the systemd timer on Linux. It checks
   every hour whether the night's run is due.

## Commands

| Command | What |
|---|---|
| `run [--if-due]` | back up now. Exit 0 good, 3 some files left out, 1 failed, 4 another run is going |
| `status`, `check` | what happened last, what's stored and what was left out; `check` prints one JSON line and exits 1 when overdue |
| `snapshots [--from target [--pc ID] [--key-file F]]` | what can be restored |
| `restore` | get files back, see below |
| `adopt [--key-file F]` | bring the target's copy back when the local repo is lost or damaged; it asks for the key if none here opens it |
| `sources [--json]` | what gets backed up, and what the last run left out (the JSON has only the parts) |
| `key show`, `key enter` | copy the key off this PC, type it back in |
| `engine install`, `target set`, `target sign-in`, `init` | setting up |

A backup is **good** only when the snapshot holds everything it was given, the local repo passes
`restic check`, every repo file is on the target at its size and the run's read-back matched. It
does not mean every byte has been read back; `status` says how much has. With no good backup for
36 hours, the next brief says so.

## Restore

    backup restore [--snapshot ID] [--part ID]... [--path REL] [--from target [--pc ID]]
                   [--key-file F] [--dry-run] [--in-place]

By default the newest complete snapshot goes into a new folder under `tools/backup/.state/restored/`,
which holds plain secrets: delete it when you're done. Unpushed work is in its `git/` folder.

`--in-place` **adds what is missing and changes nothing that exists.** Stop every Signal daemon and
close Claude Code sessions first; it refuses while a tool runs from this checkout. Tools may not know
what they did since the snapshot, so look at the scheduler, trading-desk, jobhunt and rcs before
starting them.

On a new PC: check out Signal, `backup target set ...`, then
`backup restore --from target --key-file <your copy>` (`snapshots --from target` takes it too).
This PC's own backup is used if it has one, so once the new PC has run a backup, add `--pc` for the
old one. Otherwise, with more than one PC's backup on the target, the command lists them. A
PC's id is the name of its folder under `signal-backup/` on the target; `pc.txt` there has its
name.

If `tools/backup/.state` is lost on this PC (with `backup.toml` still there), run
`backup adopt`, not `init`: it brings the target's copy and your key back, and history goes on.

### Rooms

`--in-place` does not put rooms data back yet: a restored identity that posts before it has caught
up with its members breaks itself. On the PC it came from, it is restored into the side folder
`--in-place` names; leave it there until the rooms update. A restore to a folder leaves the rooms
keys out. On another PC you get the room folders as plain copies, and rooms starts with a new
identity.
## What isn't in it

| What | A restore loses | How it comes back |
|---|---|---|
| Claude Code chats: agents' own chats, saved long tool outputs, chats a tool started outside Signal's main checkout, every chat older than 14 days | reading or resuming them | it doesn't; handoffs, memory, commits and `life/` hold the results |
| pictures, video, arrays (`npz`, `npy`, `pkl`) and programs under any `.scratch/` | old screenshots, test frames and simulation results | rerun it |
| unchanged and ignored files in linked worktrees inside a backed-up folder | the checkouts | `git worktree add` into a new folder, then copy the saved files over it |
| browser screenshots, whiteboard camera pictures | the pictures | made as you go |
| installers (`.exe`, `.msi`) the browser downloaded | the installers | download again; copy one worth keeping into `life/` |
| `*.log` in tool state and in `tools/*/.logs/` | old logs; Job hunt's status until its next run | made as you go |
| virtualenvs, `node_modules`, caches, models, browser profiles | nothing of yours | rebuilt, or sign in again |
| `.git` in Signal's checkout | the repo's history | clone, then fetch the bundle |
| files git ignores in other projects | those files | add the folder to `extra_paths` |
| commits already on a remote's default branch | nothing | clone |

`[sources] extra_paths` brings any of it back: a path listed there wins over these rules. What
`[sources] exclude` names (folders or files) is left out too. `status` shows each line with its size
as of the last run.

**Never lost to these rules:** every file git calls changed or untracked, in every checkout, every
unpushed commit and every stash. A worktree copy inside a backed-up folder is saved whole if git
can't fully list it (broken, a path too long for it, a file marked skip-worktree, a submodule).
A separate repo inside a git-ignored folder of such a copy isn't looked at. Besides files a
program remakes, the one thing that drops a changed file is your own
`[sources] exclude`: the run then names it in a warning, unless the entry is that very file.
Unpushed commits and stashes are bundled even if the whole repo is excluded.

Also: a live database that is new or changed inside a worktree copy is saved as it is, not through
a clean copy, and a picture that only a `.scratch/` holds isn't saved unless git lists it as
changed. Folders in no part aren't looked at. Secrets tied to one PC (Windows DPAPI) don't open on
another. Settings are in `backup.toml` (see `backup.example.toml`).

A renamed PC keeps its old name on the target until you run `backup target set` again, which
also brings `HOW-TO-RESTORE.txt` there up to date.

## Storage

Kept are 7 daily, 4 weekly and 3 monthly snapshots; old data is pruned weekly. `[keep] cap_gb`
(20) caps the stored size: `status` shows it, and the brief warns from 80% and again when it's
passed. **The cap never deletes a snapshot early** and backups go on in full, so leave a folder out
or raise it.

On Proton, files the backup drops go to the trash, which counts against your storage. Each run then
deletes this PC's own ones from there, and warns if any are left. It never empties the trash;
`config` and the two text files stay in it.

## Code

`src/signal_backup/`, one README per package: `parts`, `staging`, `engine`, `key`, `target`,
`config`, `cli`, and:

- `run/`: `run_backup(deps, if_due) -> RunOutcome`, retention, when a run is due, the status file,
  and the commands other than `restore` (the less frequent ones in `run/admin/`).
- `restore/`: `run_restore(paths, options)`. `rooms.py` holds the rooms rules, `place.py` the one
  way a file is added.

State is in `.state/` (owner only). `backup.log` there holds words and counts.

## Tests

    uv run --project tools/backup --frozen pytest

Tests that need the real restic skip unless it is on `PATH` or `SIGNAL_TEST_RESTIC` names it.
`tests/drill/drill.sh` is the restore drill for the Arch VM.
