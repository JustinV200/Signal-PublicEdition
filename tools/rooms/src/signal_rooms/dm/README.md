# signal_rooms.dm

Direct messages: a room whose `create` entry names one other person (`dm_with`, `dm_node`). The
log, sync and chat are the ordinary ones. That person needs no code, invite or vote; only
`dm_join`, `dm_folder` and `leave` are allowed, so nobody has owner powers.

## Public API

`open_dm`, `accept`, `set_folder`, `end_dm`, `block_person`, `list_dms`, `tick_dms` (the worker),
`register_dm_rpc` and `CARD_METHOD`. The routes are `/dm/{open,list,mode,end,block}`, console only.

Direct messages are left out of `load_rooms` and `RoomSet.all` unless asked (`dms=True`). Their
log lives in `<state>/dm/<first 16 of the id>` (short, for Windows' path limit), which managed agents can't reach.

## The folder

`/dm/mode` signs one person's yes; it is on once both said yes, and either turns it off for both.
The worker then makes `<rooms home>/<their name>` (within 30 s) and `files/` syncs it like a
room's folder. Turning it off stops syncing; the files stay on both PCs.

The words to show before the first yes: "Files in this folder sync to <name>. Agents on this PC
can see the folder and its files, as with any room folder."

## Depends on

`membership` (signing, joining, leaving), `log`, `store`, `sync`.

## Accepted limits

- A cancelled request leaves their list within 30 s, and accepting it is refused, while you can be
  reached; otherwise they can accept it, and it then disappears.
- A file that differs after the folder was off and on is a conflict: one version keeps the name, the
  other becomes a "(conflict from ...)" copy.
- A files folder you delete isn't made again: put the folder back and its files return. The other
  person's copies are untouched.
- `/dm/block` alone leaves an open direct message's folder syncing: end it (`/dm/end` with
  `block: true`).
- Two DMs with one person can both open in a rare race; the app shows one, the other is in `older`.
- You can't write before they accept.
- Someone who changes PC or key, or whose device id changed before accepting, starts a new DM.
- The sender isn't told of a block; it just stays waiting.
- A request can't be declined, only left alone or blocked.
- An open DM goes on after you stop sharing rooms.
- An agent can tell from connection lists that a DM may exist. It can't read who said what.
- A leave made offline ends the DM for the other person at the next sync.
- A stolen key can write as its owner until you end the DM and block it.
- A delete made before the folder was turned off can still arrive after it is on again.
- No unread counts, events, notices or forward button; to show an agent something, copy it over.
