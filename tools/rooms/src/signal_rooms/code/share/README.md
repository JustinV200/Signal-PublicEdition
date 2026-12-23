# code/share

A member's own agent shares a file from a repo linked to the room (or a worktree of it):
`rooms share send --room ID --agent LABEL PATH`. The file is read once into our state folder,
judged, then placed at `shared/<our fingerprint>/<stem>-<8 hex><ext>` and posted as a version
signed by the member and labelled with the agent. Full trust rooms only.

The room's `file_sharing` setting: `on` places at once, `ask` (the default) waits for a yes in the
console that names the exact sha256, `off` shares nothing. Never shared, whatever the setting:
excluded paths, ignored, flagged (assume-unchanged, skip-worktree) or filtered files, links,
hardlinks, anything under `.git`, `.state`, `.cache` or our state folder.

Public API: `ShareService`, `ShareError`, `MAX_SHARE_BYTES`. Routes: `daemon/api/routes/code_work/
share.py`. Depends on `choices`, `code/git`, `code/repos`, `files`, `files/transfer`, `events`.

## Accepted limits

- Ignored, flagged and filtered files can't be shared at all.
- Over 100 MiB is refused; put the file in the room folder by hand.
- No limit per hour with the setting `on`.
- The default is `ask`, not the spec's `on`: `ask` is stricter and is what an ended agreement
  falls back to.
- A secret copied into an allowed file, or a file an agent puts in the room folder itself, isn't
  caught.
- Any local caller with the CLI token can ask for a share, and the agent label is its own word.
- An agent that can write inside the repo's `.git` and outside it can make a folder look like a
  worktree. Inside the clone only the excludes then apply by the clone's paths, so this also gets
  past the ignore rules and the folder list.
- Another member can block shares by posting a file named `shared`; delete it.
- A crash between moving and posting makes the scanner post the file without the agent's name.
