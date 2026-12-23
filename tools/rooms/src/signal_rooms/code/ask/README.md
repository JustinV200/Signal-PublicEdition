# code/ask

Ask another member's agent a question about their current code (spec 7.9a, "Ask their agent").
Works in Secure and Full trust. The answering member needs no tool pick and gets no prompt.

## Flow
1. A sends `ask_start`; B's daemon queues it.
2. B's daemon builds B's filtered tree and writes the shared files into a temporary folder.
3. It starts a read-only agent on that folder through `sessions room-request` (B pays).
4. A polls `ask_result`. The folder is deleted when the job ends.

## Wire (rpc in the room's frame, Secure or higher on both sides)
- `ask_start` `{ask: 32 hex, question: 1..8000 chars, repo: 16 hex | null}` -> `{state}`. The same
  `ask` from the same sender again starts nothing.
- `ask_result` `{ask}` -> `{state: queued|working|done|failed|unknown, text, error, truncated}`.
  `text` is at most 49,152 UTF-8 bytes. `error` is one of the fixed words in `model.py`.

Limits: 1 unfinished ask per member per room, 2 in total, 20 per member per hour. Answers are
kept in memory for 1 hour (at most 64), only the asker can read one, and a restart forgets them.
A job gives up after 20 minutes.

## What the folder leaves out
Every path `is_shared` refuses, whatever its version (so a committed `.env` is left out too), and:
symlinks and submodules; files flagged `--skip-worktree` or `--assume-unchanged`, or removed
with `git rm --cached` and ignored; names Windows can't hold, temp and system files; `CLAUDE.md`,
`CLAUDE.local.md`, `.claude`, `.mcp.json`, `.git`; files over 5 MB; names equal ignoring case
(both). Over 20,000 files or 200 MB the ask fails. Files are raw blob bytes (no checkout, so no
smudge filter runs), read-only, never executable.

## What the answer loses
Paths to the temporary folder, and the temp and home folder prefixes, are removed (they hold
the member's user name). This is best effort: an agent told to spell a path out some other way
can't be stopped. A raw answer over 196,608 characters is refused whole. When files were left
out the answer opens with "Some files aren't shared.", naming and counting none. The rules,
membership and mode are checked again when the agent finishes, and the rules once more each time
the answer is fetched: the same mode agreement, the repo still linked and shared, and every file it
was made from still shared. A change drops the answer for good.

## Public API
`send_question(engine, room, member, question, repo)`, `fetch_answer(engine, room, member, ask)`,
`register_ask_rpc(engine, service)`, `AskService(engine, state_dir, sessions, clock)` with
`offer`, `result`, `run` and `run_next`, `sweep_old(state_dir)`, `AskError`,
`MAX_QUESTION_CHARS`. `sessions_call` is the real `sessions` argument of `AskService`.

Subfolder `tree/` selects, writes and deletes the folders.

## Depends on
`code.git`, `code.repos`, `code.snapshot`, `files` (path rules), `sync`, `wire`, `checks`,
`log.rules`, `sidecar`, `paths`, and the `sessions` command.

## Known limits
- A repo unshared and shared again between two fetches, with no change of mode agreement, keeps
  the answer: it is only judged when fetched.
- A changed file that is hardlinked, or was replaced by a symlink, stays at its base version
  when the base has it, so the agent reads the old code as current.
- A secret pasted into an ordinary shared source file can't be recognised.
- An exclude added after the agent has started doesn't pull back files already written; the
  agent still reads them, but its answer is dropped.
- Sessions has no cancel. After a timeout the agent can keep running: sessions applies its
  30 minute cap only when its next room request starts, and until then the agent counts toward
  sessions' limit of 4. Its files are deleted under it; on Windows the empty folder it holds
  open stays until the sweep at the next daemon start.
- Stopping the daemon while a sessions call is in flight can leave a folder, until the next start.
- A shared file whose full temp path is too long for this OS makes the ask fail.
