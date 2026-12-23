# signal_rooms.membership

Joining, leaving and running a room. Every log entry this install signs goes through
`entry_signer.py`. `must_follow.py` picks the parent an entry is signed on; `entry_parent.py` checks
the log would place it there and tries others.

## Public API (`from signal_rooms.membership import ...`)
- `EntryRefused(ValueError)`: the schema refused a draft or the log would drop it (words for the
  user).
- `draft_entry(room, key, op, fields, ts) -> SignedRecord`: the caller holds `room.lock` and
  appends it. Seq is 1 + the highest seq of `key`'s entries in the log.
- `sign_and_append(engine, identity, room_id, op, fields, ts, *, precheck=True) -> str`: one lock
  across draft and append, so two requests never sign the same parent and seq. `precheck=False`
  skips the trial replay (test signing only).
- For `admin/` only, from `entry_signer.py`: `Draft`, `plan_entry` (a draft and what else it would
  change) and `append_draft` (the same, stored).

## The rule
**A signed change either takes effect as today's rules would apply it to today's state, with
nothing else changed, or the caller is told what else it changes, or that it didn't happen.**

A draft moves the log's order: its parent chain is placed ahead of rivals. So every draft is
replayed with the stored log before it is stored, and one function (`entry_parent.judge`, over
`entry_judge.compare`) compares the state after it with today's state plus the change:
- **Refused first:** today's rules are checked before any replay, so an entry can't slip in ahead of
  the change that forbids it.
- **Missed:** a fact the change asked for isn't so. That parent is no good. If none works, the
  change is refused (`CONFLICT_TEXT`) and nothing is stored. Not asked for: who votes on a request
  that is open, and the device, mode and admission of someone the change lets in. Those are changes.
- **Changes:** anything else that differs. The first parent without any wins. If there is none, the
  one with the least wins: people, kicks and ownership count before roles, modes, settings and
  codes, then small things, then entries that merely stop counting. The changes are reported.
- **Next parent** (`parent_search.py`): each fact a trial missed or lost was made so by some entry;
  the parent with the most of those behind it is next. The first is the last entry above everything
  the draft depends on (`must_follow.py`): the kick for a reinstate, the request for a vote, the
  entry that let its author in. Later ones stay above the same things unless none of those works.
  Eight are tried at most.
- An action holds the room's lock throughout. A preview replays a copy of the log (`log_copy.py`)
  without the lock. For an action that needs the recovery code it does so with three made-up
  signatures, up to eight trials each, since the real one can settle a tie differently.
- A rotate's parent is the last entry the owner trusts, so it isn't searched, only judged.

**Limit:** an entry has one parent. When today's state rests on entries on separate branches, such as
votes signed side by side, no parent may keep them all. Then the change is reported or refused. Only
a second parent in the log format can fix that.

`recovery_file.py` seals a new recovery code on disk (`seal_code`, `unseal_code`, `code_path`); create
and the hand-overs write it, `admin/` shows and forgets it.

## Sub-packages
- `admin/`: the room owner's and managers' actions (kick, leave, roles, settings, transfer...).
- `join/`: create a room, make join codes, join by code, the pre-join summary and the votes.
- `report/`: the join report each member sends the others (tools, computer, ticked extras).

## Depends on
`log`, `signing`, `sync` (the engine and open rooms), `identity`.
