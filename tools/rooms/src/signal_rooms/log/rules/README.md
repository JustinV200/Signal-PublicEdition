# signal_rooms.log.rules

Who may do what in a room (spec 7.7), decided from the replayed log alone. Pure: no I/O, no clock,
states are never mutated. Roles never come from a `role` field or a peer's claim.

## Public API (`from signal_rooms.log.rules import ...`)
- `RoomRules(hooks=Hooks())`: `empty`, `check`, `apply`, `rank` (kick and leave rank first among
  their author's entries), `subject`, `voided`, `settle`, `holder`, `removes`, `uses_code`, `is_authority`.
  This is the `Rules` interface the orderer (U07, `log/order`) calls. The wired object is
  `signal_rooms.log.recovery.ROOM_RULES`; a bare `RoomRules()` keeps `refuse_recovery`.
- `RoomState`: owner, members (standing), managers (promotion order), powers, grants, modes,
  codes, invites, join requests, kicked keys, cut-offs, recovery key, `owner_epoch`.
- Role queries: `is_owner`, `is_manager`, `is_member`, `is_in_membership`, `can_invite`,
  `can_override`, `can_change_settings`, `can_clear`, `can_manage_shared_files`, `successor`,
  `effective_mode`.
- `Hooks(recovery=..., join_pass=check_join_pass)`: the recovery-key check and the join pass
  check. The default recovery check refuses every recovery-key op (transfer, step-down, owner
  leave, rotate); `log/recovery` wires the real one. The join pass check is the real one.
- Join pass (`join_pass.py`, `PassClaim`, `sign_pass`, `check_join_pass`): every `code_create` and
  `invite` commits a `pass_key`. A `join_request` / `invite_accept` carries `pass_sig`, the
  signature of that key's private half (held only in memory by the author's daemon) over
  `b"signal-rooms join pass v1\x00" + canonical_bytes({room, ref, joiner, endpoint, ts})`, and
  must use the pass's `ts`. So a join proves the code, can't be dated onto a dead code and can't
  name another device. The pass isn't a log entry: humans still sign every entry.
- Admission (`approve` or `override`) gives the joiner the lower of the room's mode and the
  request's `mode` (what they confirmed). `reinstate` gives the lower of the room's mode and the
  member's own mode when kicked (kept on their `Cutoff`, and lowered by any later room mode
  down). Raising them after that takes their `opt_in`, signed after the last change down.
- **Live requests** (`requests.py`, run by `RoomRules.apply` after every op): a person has at most
  one live request, and it stays live only until something newer happens to their membership,
  whichever comes first: a newer request, an admission, a reinstate, a kick or a leave. Votes on a
  closed request do nothing. In the state, a request is `pending` only while its joiner isn't a
  member and has sent no newer one; a closed one is `denied` with `closed_by` saying why.
  It waits for the owner and the members it was signed after. One who is kicked or leaves is no
  longer waited for, which can let the joiner in; one who approved can't deny any more. A new owner
  is asked in place of one who hadn't said yes.
  "Newer" means later in the log's order. Limit: a request from a device that was offline, or that
  hadn't seen the newer one, can arrive much later, be ordered after it and close it, even when
  the newer one was confirmed at a lower mode.
- **Coming and going.** A join must sit on its author's last kick or leave, and a reinstate on the
  kick it undoes. Someone let in by votes is admitted by their *request*: `admitted` names it, not
  the vote that completed it, which a late entry can change. A member's entry counts if it came
  after their admission or sits on their last kick or leave, and isn't numbered below the request
  that let them in (`is_in_membership`). A kick is stricter: it is refused unless it came after
  its target's admission, so an old one can't put out someone who came back.
- `EntryView`: what a rule reads of an entry (`hash`, `author`, `body`, `saw`, `came_after`,
  `sits_on`).

## Layout
`state.py` (the state), `roles.py` (queries), `op_rule.py` (shapes), `rules.py` (generic gate,
rank, subject, voided, settle), `requests.py` (which join requests are live), `ops/` (one `OPS` table per
topic: admission, invites, removal, role_ops, owner_ops, room_ops; `member_edit.py` has the shared
add/remove edits).

## Depends on
Nothing outside this package at runtime except `signal_rooms.signing` (canonical bytes for the
join pass). Tests validate entries with `signal_rooms.log`.
