# events: the room event feed

One local, append-only feed of what happened in every room on this install, for agents, the
scheduler and the console. It only reads the log and content: it signs nothing, sends nothing to
peers and adds no wire type. The important events also go into the owner's brief.

## Kinds

`who` is a member's key (64 hex).

| kind | `who` | `data` |
|---|---|---|
| `message` | author | `{hash, thread: "chat"\|"agent", text, truncated}` |
| `mention` | author | as `message`; it replaces `message` when the text names us |
| `join_request` | joiner | `{request, name}` |
| `kick` | kicked key | `{by, is_me}` |
| `warning` | null | `{code: "mode_changed"\|"room_ended"\|"owner_changed", old, new}` |
| `overlap` | the other member | `{thread: "agent", repo, shared, task, text, truncated}` |
| `conflict` | the other member; null for main and for someone we can't look up | `{repo, shared, with_main, text, truncated}`; `with_main` tells those two apart |
| `file_shared` | the signer | `{path, size, agent, version}` |
| `share_waiting` | our own key | `{id, name, size, agent}` (pushed by the sharing code) |

An event is `{id, room, room_name, kind, who, who_name, who_key, ts, seen_at, data}`. `who_key` is the
short fingerprint of `who` (`K7Q4-MZ2A`, as the room screens show a person), null with `who`. `ts` is the signer's
claim, for display only; order follows the cursor. `text` is capped at 4000 characters and other
strings at 500, `shared` at 50 paths and 4000 characters in all; `truncated` says that `text` or
`shared` was cut. `room_name` and `who_name` are looked up when read.

A page also ends early, with `more: true` and the cursor at its last event, before its reply would
pass 512 KB as sent (the daemon escapes everything that isn't ASCII, so one emoji is 12 bytes). It
always holds at least one event. On disk one event is at most about 52 KB, so 20000 are about
1 GB.

## `in_room`

A `/events/list` reply to a request that names a `room` also has `in_room`: true while we're a member
of a live room with that id on this PC. False only when we know we aren't: not in the rooms index,
`removed` or `ended` there, or kicked or ended in the log. Old events stay readable, and an ended
room can still show a last message after it first reads false. When the daemon can't tell (a join
under way, so the index says `pending`; an unreadable index; sync not up; the room not loaded, or its
log unreadable or behind), the request fails with "This room isn't ready yet. Try again in a
moment." A request that names no room is never refused for this.

## Cursor

`"<feed>-<seq>"`. `feed` is made with the database, so a cursor from a replaced database is
recognised. A cursor from another feed, past the newest event, or before a trimmed event that the
request's `room` and `kinds` match gets the newest page and `reset: true`; events trimmed from
other rooms or kinds don't matter. Without `since` you get the newest page.

What `more` means ("matching" is the request's `room` and `kinds`; trimmed events never count):

- A page after a cursor (`since` sent, `reset: false`): `true` means newer matching events are
  stored after `cursor`, so ask again with it.
- A newest page (no `since`, or `reset: true`): `true` means a matching stored event isn't in this
  reply. With exactly `limit` events, what's missing is older: `cursor` doesn't lead there, so raise
  `limit` (at most 200) or narrow by `room` or `kinds`. With fewer, the reply was ended early for
  its size: newer events follow `cursor`, and older ones may be missing too.

Each room keeps 5000 events of each kind. Past 20000 in all, the kinds a member can cause at will
lose the oldest of their largest groups; `join_request`, `kick`, `warning` and `share_waiting` never
pay for those, and nothing is trimmed while it waits for the brief. The exact rules are in
`store/README.md`.

## Withdrawn events

When the room stops accepting an item (say, a kick's cut-off leaves it out), its event stays in
place with the same `id` and order, but the member's text in `data` is blanked (`text`, `path`,
`agent`, `task` are `""` and `shared` is `[]`) and `data.withdrawn` is `true`. It no longer counts
as unread and is dropped from the brief if it was still waiting; an entry already in the brief
stays there. No new event says so, so a client that keeps events should list them again when it
sees a `kick`. If the item is accepted again, its event gets its text back (an `overlap` only while
both intents are active).

## A room that is no longer ours

After we leave or are removed, or the local copy is deleted, the worker blanks the member text of
all the room's events the same way (also `name`), and they stop counting as unread or waiting for
the brief. Only the event saying we were removed stays as it was; leaving makes no event. That
text doesn't come back on a rejoin.

A kick of us that the log later voids (a manager kicked us, and their demotion arrived later) has
already cleared the room's unread and text, and they stay cleared. New messages arrive normally.

Removed and withdrawn text is overwritten in `events.db` and its WAL is emptied.

## Reading from a shell

`rooms events [--since CURSOR] [--room ID] [--kind K]... [--limit N]`, or `rooms events --unread`.
The output is one trusted line, then `<untrusted_room_content>`, one line of JSON and the closing
tag. Every `<` in the JSON is escaped, so to parse it, take the second line and drop the two tags.
Marking a thread read (`/events/read`) is console only.

## Behaviour

- A room's first pass keeps history quiet: dated items more than 5 minutes older than it make no
  event. Pending join requests are always events.
- Later passes keep old `message`, `mention` and `file_shared` items quiet too. `ts` is the
  signer's claim, so a member who backdates one hides only their own notification (the chat still
  shows it). Kicks and overlaps are reported whatever their `ts` says.
- An ended room is still followed. After we leave or are removed, only our own kick is reported
  and the room is forgotten, so a rejoin takes a new baseline.
- A room's first baseline is saved with its first events: a pass that fails to store them is
  still the first pass next time.
- A baseline taken while the PC clock was ahead is lowered on the first pass after the clock is put
  right. Items that arrived before that stay quiet.
- Overlaps compare our intents with others', using each member's 20 newest active ones on the same
  repo and branch. The work is bounded per pass; `sources/README.md` says how.
- The brief gets join requests, mentions, kicks, warnings, overlaps, conflicts, our own shares
  and shares waiting for an answer, always `--untrusted`. Per room and hour: 20 for mentions,
  overlaps and conflicts together, 10 join requests, 20 of each other kind; our own removal is
  not capped. The detail starts with the member's short key fingerprint, as names are self-chosen.
- An entry whose `brief` command is still running when the daemon stops is sent again after the
  restart: a rare double entry rather than a lost one.
- When `events.db` won't take the outcome of an entry, the sender remembers it and writes it
  later; `brief` isn't run for that event again while the daemon lives.
- Only the real state folder runs the real `brief`; any other appends the arguments to
  `SIGNAL_ROOMS_BRIEF_LOG`, or does nothing.

## Not covered

- Invite cards belong to no room log yet, so they make no event.
- Desktop notifications belong to the console.

## Public API

`EventFeed` (the `events` component: `add`, `page`, `unread`, `mark_read`), `Found`, `KINDS`,
`EventError`, `Collector`, `BriefSender`, `pick_runner`, `lookup_names`, `DEFAULT_PAGE`,
`MAX_PAGE`. `daemon/workers/events.py` runs it.

## Depends on

`chat`, `code` (intents, conflicts, repos, git), `files`, `log`, `membership.join.summary`,
`sync`, `daemon.context`, `owner_only`, `paths`, and the `brief` CLI (run as a process).
