# code/repos

Local clones linked to a room, and the rules for what may leave this machine.

- `links.py`: `code_repos.json` per room, `LinkedRepo`, `RepoRules`, `load_links`.
- `in_force.py`: `links_in_force(state_dir, room, agreement)`, the repos as they count now.
  `shared` is a permission of the mode agreement it was chosen under (`choices/`, kept in the
  file as `mode_stamp`): after a rejoin, a kick or a new mode agreement it reads and is saved as
  off, with one notice. Branches, folders and excludes stay. Whatever may send code reads the
  links here, inside `choices.agreed`; `load_links` is only for those that need the paths.
- `linking.py`: `link_repo`, `unlink_repo`, `set_rules` (the daemon is the only writer). The
  first and last take a `LinkTarget`; they are refused when we aren't in the room or can't tell
  yet, except turning sharing off, which like unlinking always works. `link_repo` runs git before
  the save; its `hold` argument re-enters `agreed`, and a changed agreement refuses the link.
- `sharing.py`: `is_shared(repo, branch, path)`, the one answer for snapshots, ask-their-agent
  and file sharing. Fails closed. `is_branch_shared(repo, branch)` answers the branch half alone.
- `patterns.py`: `BUILTIN_EXCLUDES` (always apply, can't be removed or negated), validation,
  and path matching (case and trailing dots/spaces are folded; `:` streams and `..` refused).
- `remote_url.py`: `strip_credentials`, `remote_key` (same remote, same key, in any URL form),
  `repo_id`.

Depends on `signal_rooms.code.git`, `choices`, `checks`, `owner_only` and `paths`.
