# signal_rooms.choices

The permissions a member gave a room belong to one membership and one agreement. They never come
back on by themselves after a kick, a rejoin or a lowering of the room's mode. Only a new click
turns one on again. **A permission ends, a refusal stays**: a reset keeps `off` and `ask` for file
sharing and `False` for `contribute`, and turns a `contribute` of True into False.

## The stamps

`Agreement(membership, mode)`, two sha256 hex strings, saved next to the settings. `OUT` (both
None) when the log doesn't have us as a member, the room has ended, or our key is bound to
another device. None when we can't tell yet (the room isn't open, or a log file couldn't be
read): permissions then read as off and nothing is written.

- membership: what let us in, our stored leaves and last placed cut-off (`sync.admission_of`),
  and every stored `device_rebind` of ours.
- mode: the membership stamp, our effective mode, the last placed lowering to below it that is
  placed after what let us in, and every stored `opt_in` and `mode_change` of ours.

| Setting | Follows |
|---|---|
| `skill_auto_approve`, `approved_skills`, `tool_picks`, `room_full_auto`, `file_sharing` | mode |
| linked repos' `shared` (kept in `code_repos.json`, reset by `code/repos`) | mode |
| `contribute`, `member_relay` | membership |
| `sync_email` | nothing, never reset |

A reset saves a new `access_rev`, so a late click from before it can be refused.

## The locking rule

In the daemon, get the agreement only from `agreed`, and do the read or change inside the block.
Otherwise a slow reader can judge a new choice by its old agreement and wipe it. Lock order: the
caller's own lock, then the room lock, then the settings lock. Never take a room lock inside
`change`.

Only `choices`, `store` and `membership/join/joiner/confirm.py` may call `load_room_settings`.
Turning something off needs no agreement: it goes through `store.update_room_settings`.

## Routes (`daemon/api/routes/choices.py`)

- `/choices/notice` `{"room": <64 hex>}`, any caller.
- `/choices/notice/seen` `{"room": <64 hex>, "id": <int 0..2^53-1>}`, console only.

Both answer `{"reset": null}` or
`{"reset": {"id": int, "why": "membership" | "mode", "dropped": [name, ...], "text": str}}`.

- `dropped` is never empty and in this order: `member_relay`, `contribute`, `tool_picks`,
  `room_full_auto`, `skill_auto_approve`, `approved_skills`, `file_sharing`, `linked_repos`.
- `null` also when we're out of the room, it isn't open, or sync is off. A wrong `id` is no
  error: the notice comes back unchanged. An unknown room is the error `no room <id>`.

## Public API

`OUT`, `Agreement`, `agreed`, `read_choices`, `change_choices`, `check_agreed`,
`ChoiceRefused`, `next_rev`, `note_dropped`, `read_notice`, `mark_seen`.

Depends on `store`, `sync`, `log.rules`, `content` (`LogView`). Nothing in `sync`, `store` or
`log` may import it.
