# repos

Finds the owner's local repos and their existing Claude Code sessions, and manages the managers' worktrees.

- `find_repos(roots, max_depth, claude_projects_dir=None)`: returns `Repo(name, path, is_git)`.
  - Finds git repos up to `max_depth` below each root. It skips `node_modules`, `.venv`, caches and build output, and never follows links or junctions.
  - Also returns folders under the roots where Claude Code has already run, read from the `cwd` in `~/.claude/projects` transcripts. Many of the owner's project folders (e.g. `C:\src\webshop`) aren't git repos themselves.
- `resolve_repo(repo, repos, roots)`, `locate_repo(repo, roots, max_depth)`: turn a path or name into one folder inside the roots.
  - Name matching tries an exact case-sensitive name, then an exact name ignoring case, then a unique substring.
  - Raises `RepoNotFoundError` when nothing matches or several repos do.
- `require_inside_roots(path, roots)`: the containment check behind every session folder.
  - Refuses UNC and device paths (`\\host\share`, `\\?\`, `\\.\`, and mixed forms like `/\host\share`) from the text alone, using `PureWindowsPath(...).drive`. Even resolving such a path opens an SMB connection.
  - Resolves with `strict=True`, following links and junctions.
  - Requires the result to be inside a resolved root; otherwise raises `RepoOutsideRootsError`.
- `is_within(folder, root)`: whether a resolved folder is root or below it, ignoring case on Windows.
- `list_transcripts(repo_path=None, limit=20)`: returns `TranscriptSummary` (session id, last modified, truncated first prompt, title, cwd), newest first. It wraps the SDK's `list_sessions`.
- `read_subagent_transcripts(session_id)`: returns each saved subagent of a session (`SubagentTranscript`: tool call id, kind, description, finished, newest steps, `modified_at`), read from `<project>/<session id>/subagents/`.
- `read_conversation_turns(session_id)`: whether a session's transcript has a reply from the model, and its newest prompt and time (`ConversationTurns`, None without a readable transcript). A restart uses it (`daemon.lifecycle`).
- `has_transcript(session_id)`: whether a transcript file exists; raises when a folder can't be looked into, so "can't tell" is never "no".
- `find_transcript_cwd(session_id)`: the folder a session ran in, used to resume it.
- `subagent_log/`: one subagent's full log, paged and read only (`find_subagent_log`, `read_page`); see its README.
- `worktrees/`: one git worktree and branch per manager that writes code (spec 7.2, plan D4). Public API in `worktrees/__init__.py`:
  - `create_worktree(repo, name, roots, *, scratch=False)`: adds `<repo parent>/.signal-worktrees/<repo>/<slug>` on a new `mgr/<slug>` branch (`scratch/<slug>` when `scratch`, plan D11) from the default branch, outside the checkout so it never shows in `git status`. It copies the main checkout's `CLAUDE.local.md` and `.claude/settings.local.json` in when they exist and git ignores them in the worktree (a copy git doesn't ignore would leave the worktree dirty, so it is skipped and logged). The `create_manager` op calls it when `writes_code` is set, moving a given `cwd` to the same folder inside the worktree.
  - `land_worktree(worktree, roots)`: refuses a `scratch/` branch (and `sessions land` refuses any record marked scratch); otherwise fetches origin (if any), fast-forwards the main checkout's default branch to origin's, rebases the manager's branch onto it and fast-forwards the default branch to it. It never forces and never pushes. A conflict is aborted and returned as `needs_you` with the conflicting files. `sessions land <agent-id>` runs it.
  - `remove_worktree(worktree, roots, *, scratch=False)`: deletes the worktree and branch only when clean and merged (a scratch worktree is force-removed, only when `scratch` is passed from the record AND the branch is `scratch/`), through `git worktree remove` (no `--force`) and `git branch -D` once `merge-base --is-ancestor` has proved the branch merged (`-d` would check the main checkout's HEAD, which may be another branch). `git worktree remove` still deletes the worktree's ignored files (e.g. `.env`, build output). The `remove_agent` op calls it.
  - The default branch is origin's HEAD branch, else the main checkout's branch.
  - A stored worktree path is data on disk, so land and remove first re-check it (`layout.find_owned_worktree`): inside the roots, in the `.signal-worktrees/<repo>/` layout, not a repo or root, and listed by git as a worktree of that repo on an `mgr/` or `scratch/` branch. Anything else raises `WorktreeError`.
  - `worktree_work(worktree, roots)`: read only; `WorktreeWork(branch, target, is_dirty, unlanded_commits)` for the close confirm.
- `life_sync/`: commits the main checkout's live `life/` notes as `life: sync` (and right before a land); see its README. Imports `worktrees`.

Depends on: `text`, `git` on the PATH (for `worktrees/` and `life_sync/`), and `agents.claude`, which passes on the SDK's `list_sessions` and `get_session_info` (they honour `CLAUDE_CONFIG_DIR`).

`room_sessions.py` (`room_answer`): whether a session answered a room, known by the fixed words its first prompt starts with (`roles.ROOM_PROMPT_STARTS`): room, not a room, or can't tell (unreadable, no prompt, or a damaged line before a prompt that isn't a room's). `list_transcripts` offers only "not a room".
