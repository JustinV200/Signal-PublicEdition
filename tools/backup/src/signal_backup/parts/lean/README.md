# lean

The rules that are only for the backup: what is left out because it can be made again. fleet's
move takes all of it, so none of this is in `Part.exclude`.

- `lean_patterns(trees, checkout, days, now, copies)`: (line, reason) in the order restic reads
  them: tree rules, worktree copies, `.scratch` evidence, then `!` for each extra path.
- `chat_patterns(projects, checkout, days, now)`: which chats go. What can't be told apart stays.
- `left_out_lines(file)`, `REASONS`: `.state/left-out.json` in words.

Depends on `model` and `rules` in `parts`.
