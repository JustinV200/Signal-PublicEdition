# log/order

Turns every stored entry of a room into one total order and one state, the same on every replica
whatever order the entries arrived in. Pure: no I/O, clock or randomness.

## Algorithm
1. The log is a tree (one `parent` per entry) rooted at `create`; start from the root.
2. Entries whose parent is placed, dropped or refused (step 5) are "ready". Each round, check every ready entry
   against the current state.
3. An entry is dropped if it conflicts (same `subject`) with the latest placed same-subject entry
   its author couldn't have seen. Every visited entry gets a mark (placed: its order index + 1;
   dropped: its parent's mark); an entry saw `x` if `x` is placed and `mark[x] <= mark[parent]`.
   A `leave` never conflicts, nor does an entry with what it `sits_on`.
4. Of the entries that pass, place the lowest by: rotate first, then entries an authority later
   built on (or a use of the owner's code names), then rule rank, then lowest
   hash. Apply it and ready its children. An entry beside a removal of its author doesn't count as
   built on (`muted.py`).
5. A failing entry waits for a later place, but doesn't hold back the entries built on it; if it
   never passes it is dropped.
6. Drops are transparent: children of a dropped entry are re-checked at their own place.
7. A use of an owner's recovery code leaves out entries of that owner (`Rules.voided`); replay bans
   them and walks again until the bans stop growing. A use that ends up not placed bans nothing. A
   use waits for the entries it names in `beside`, so what its signer had seen goes ahead of what
   someone dates back later (not what sits on a refused entry). An honest entry nobody had seen by then can lose too: someone let in
   by a manager who is kicked right after the hand-over may have to ask again.
   `Rules.settle` then judges the final state (two uses side by side end the room).
8. Entries under a missing parent are `waiting`, not dropped.

## Interface
| Name | Use |
| --- | --- |
| `replay(records, rules)` | Returns `ReplayResult` (order, head, state, states, dropped, waiting, equivocations) |
| `Rules` | Protocol the rules implement: `empty check apply rank subject voided settle holder removes uses_code is_authority` |
| `Entry` / `LogGraph` | What the rules see: `hash author body op parent saw() came_after() is_newer_than() sits_on() sits_on_vote() also_approved()` |

`saw`, `came_after` and `sits_on` differ. `sits_on(x)`: x is an ancestor, which proves the entry
came after it. `came_after(x)`: x is placed no later than the entry's parent. `saw(x)`:
`came_after`, or x is an earlier entry of the same author by `seq`.

`muted.py`: someone the owner kicked or demoted, or who left, can't anchor with what they signed
beside that removal; it could be dated back. A removal by the owner beside a use of the owner's code
mutes nobody, or an old owner could undo their own hand-over. Ancestry is answered from numbers
given out in one depth-first pass (`LogGraph.span`), so it costs no memory per question.

U09 (recovery) hooks `voided` and `settle`; U10 (content) reads `ReplayResult.states`.

Depends on `signal_rooms.log` only.

## Known limit
A manager that builds a concurrent write on its own fresh entry can be ordered after the owner's
write and win: a single-parent log can't tell padding from an honest later write. The owner wins
by writing again.
A leaver's entries grind on an older parent than its leave still compete with the other entries
before the leave (bounded by having to beat that entry's hash, and anchored away once an owner or
manager writes). Entries built on or after the leave rank after it and are dropped.
