# daemon.room_mark

The room mark: what says an agent was given text from a room, so desktop control refuses it for good. A leaf package: it imports nothing from `daemon.session`, which imports it. Who gets marked and what is hidden is `daemon/room_text/`.

- `mark.py`: `RoomMark(cause, room, via, at)`. Causes: `room_text` (room text was sent to it), `agent` (text from a marked agent reached it), `unknown_history` (Signal can't know what it has read; the only one that doesn't spread). `stronger(old, new)` only ever raises: a spreading mark beats `unknown_history`, which beats none, and on a tie the old one stays. `mark_words` is the note's text, ids only. A cause unknown here (a later version's) reads as `room_text`.
- `memory.py`: `ConversationMemory`, by Claude session id, so a mark survives removal and the record cap. Kept in `agents.json` under `conversations`:
  `{"<claude session id>": {"mark": null | {"cause", "room", "via", "at"}, "owner_request": "<32 hex>" | null, "seen": <epoch s>}}`.
  A null `mark` means ours and unmarked. Above 2,000 entries the oldest unmarked go first, then `unknown_history`; an id on a record being saved is never dropped. One bad entry reads as `unknown_history`. The load rules for records are in `daemon/session/saved/marks.py`.
- `skills.py`: a skill that came from a room. The console writes `.signal-room` (the room id) in the folder of a skill it imports from a room. `room_of_call` sees a `Skill` call for it, or a `Read` of any file under a folder with that marker (the outermost one, wherever it is; a path starting with two slashes is skipped; `~`, a relative path, `/c/...` and `\\?\` are read as the Read tool reads them); `room_of_prompt` sees a prompt starting with `/<name>`. The marker unreadable gives `unknown`.
  `room_of_call` also sees the rooms MCP tools `room_read` and `ask_member_agent` (their `room`, else `unknown`). Known limit: `room_list`, `intent_start` and `wip_peers` don't mark, though they give back other members' names, file names and task lines. The mark lands when the call is made, so a refused call marks too.

The console uses the `room_mark` key on main's row in `tree` (present, even when null) as its sign that this daemon also handles `.signal-room`. So both must arrive together: never ship the key without the skill detection.
