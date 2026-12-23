# signal_rooms.membership.admin

What the owner, managers and members do to a room once it exists (spec 7.7): kick, reinstate,
promote, demote, grants, manager powers, settings, end, transfer, step down, leave, rotate the
owner key and change or opt in to the mode. Each
action signs one log entry through `membership/entry_signer.py`; the rules (`ROOM_RULES`) decide
who may, and a refusal comes back as `AdminError` in words. A signed change does what it says and
nothing else, or says what else it changes (`membership/README.md`, "The rule").

## Public API (`from signal_rooms.membership.admin import ...`)
- `AdminDeps`, `admin_deps(context)`, `AdminError`, `open_room`, `sign_entry`, `HIGH_POWER_OPS`.
- Signing: `kick`, `reinstate`, `promote`, `demote`, `set_grant`, `set_powers`,
  `change_setting`, `end_room`, `transfer`, `step_down`, `leave_room`,
  `recovery_finish`, `rotate_owner_key(deps, room, RotateRequest)`, `change_mode`, `opt_in`
  (judged against a fresh summary passed in as a function, holding the room from the look to the
  signature). Each takes `(deps, room_id, ...)` and returns `{"entry": hash, "also": [line]}`;
  `also` says what else changed and is almost always empty.
- `delete_copy_files(folder, rooms_home, room_id)`: returns what it couldn't delete, named from the
  room folder.
- `forget_room(deps, room_id, delete_copy, release)`: `{forgotten, left}`; drops a room we're no
  longer in from this PC (see below).
- `reconcile_all(deps)`, `target_status`: keep `rooms.json` status and name in step with the log (while no stored entry is by our key the status is left alone, since a member whose log is still arriving looks the same).
- `commit_if_new_owner`; `waiting_code(deps, room)` -> `{code, key}` (both None unless the current
  key's code is sealed here; AdminError if the room isn't open yet) and `forget_code(deps, room, key)`, once the person saved it.
- `log_page(deps, room_id, limit, offset)`: `{rows, counts}`; the log with each entry's verdict and drop reason, a page at a time (`offset` skips the newest rows), and how many entries are `placed`, `dropped` and `waiting` in all of it, whatever `limit` and `offset` say.
- `room_view(deps, room, names)`: the admin view (roles, what you may do, who hasn't opted in).
- `preview(deps, room, op, fields, names)`: `{op, allowed, reason, needs_dialog, title,
  fingerprint, lines, voids}`, from the action's own checks and trial replay. `allowed` is None
  when only the recovery code is still to be checked. `fingerprint` is the target's, to show beside
  the self-chosen name. What else would change is in `lines`, the most serious first (people,
  kicks, ownership and recovery are never cut from a long list), and makes `needs_dialog` true.
  `voids` are the log rows a rotate undoes; `depends` marks one the old key didn't sign, which
  falls because it needed a voided entry.

## Decisions
- Reinstate carries the device the member had before the kick (found among the room's KICKED
  peers); without it the member would have no bound node and could not rebind.
- Status (`member`, `removed`, `ended`) is set by `reconcile_all` every 5 s (the `admin` worker).
  `removed` stops chat and files (they need `member`); the log keeps syncing.
- Leave keeps or deletes the copy. Delete removes everything in the room folder except
  `log/*.json`, only when the folder sits directly in the rooms home and holds this room's create
  entry (checked before signing and again before deleting). Right before every removal the path must
  still lead to the folder that was entered, so another room or a link put in its place partway, at
  any level, is safe. Limit: a swap in the instant between that look and the one removal after it;
  links are unlinked, never followed. It clears read-only bits, carries on past a file it can't
  delete and names what is left. The owner's leave, transfer and step-down need the typed
  recovery code.
- Forget signs and posts nothing. It is refused while we're a member of a live room or still
  joining one. The room leaves the index first, then the workers let go, then the copy (if asked;
  `log/*.json` stays) and `<state>/rooms/<id>` are deleted. Limits: forgetting a room whose folder
  is gone while we're still a member, or right after a leave nobody has pulled yet, leaves us listed
  for the others; ask someone to remove you.
- The new owner commits a fresh recovery key by itself. Every new code (create, commit, rotate) is
  sealed on disk before its entry is stored, one file per key, and shown by `waiting_code` until
  `forget_code`, so a crash or a closed page doesn't lose it.
- A leaver's own later entries rank after its leave and are dropped (`log/rules` rank).
- A rotate is signed by the recovery key on the install that holds the code, parented on the last
  entry the owner trusts: a placed entry, no older than the last owner change or recovery commit.
  The rules read it against everything placed at or before that parent, not just its ancestors.
  The parent must also sit on the last owner change. The new key is a current member who had
  joined by that parent (their new PC), or a key that was never in the room.
- The rotate preview replays an unsigned stand-in for the entry, so it lists what the real one
  undoes. The previews of a transfer, step-down and owner's leave use a made-up recovery signature
  that only that replay accepts.
- Every signed entry is first replayed with the stored log (`entry_signer.py`). If it would be
  dropped nothing is stored, so a refused rotate, transfer, step-down or leave doesn't spend the
  recovery code.
- A rotate is refused while the room is `pending`: a joiner may not hold the old key's items yet,
  and naming no last item would void them all.
- A refused recovery commit is retried only once the log holds a new entry.
- A rotate's fresh recovery code is returned and sealed until saved. The rotated-out install shows
  `removed`.

## Depends on
`membership.entry_signer`, `sync` (engine, open rooms), `log` and `log.recovery`, `store`,
`secrets`, `identity`, `paths`, `membership.join` (forget's join lock).

