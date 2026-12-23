# signal_rooms.membership.join

Make a room, make join codes, join a room with a code, and vote on who comes in (spec 7.7
"Join", "Before you join", "Room identity and joining"). Every signature is made through
`membership/entry_signer.py`; the log rules decide what is allowed and a refusal is a `JoinError`
in words. Invite by name (`invite/`, U13b-3) feeds the same joiner flow.

## Public API (`from signal_rooms.membership.join import ...`)
- `JoinDeps`, `join_deps(context)`, `JoinError`, `open_room`, `own_name`, `join_lock`.
- Host side: `create_room(deps, name, mode) -> CreatedRoom` (its recovery code sealed until saved),
  `make_code`, `revoke_code`, `list_codes`, `close_dead_codes`, `revoke_expired_codes`,
  `pending_requests`, `vote(deps, room, request, "approve"|"deny"|"override")`.
- Joiner side: `join_by_code`, `start_join(deps, Invitation)`, `build_summary`,
  `confirm_join(deps, room, Confirmation)`, `decline_join`, `join_status`, `advance`,
  `advance_all`, `load_record(state_dir, room)` (the join record, read only),
  `has_record(state_dir, room)`.
- Invite by name: `invite_people`, `invite_person`, `describe_cards`, `accept_invite`,
  `decline_invite`, `InviteKeys`, `register_invite_rpc` (see `invite/README.md`).

## Flow
1. **Create:** folder, `create` entry (with `owner_name`), `rooms.json` member, recovery code shown (and sealed until saved).
2. **Code:** the `code_create` entry is signed but not stored, the rendezvous is opened on the
   PairHost (secret and pass key in memory only), then the entry is appended (D10). Revoke logs
   `code_revoke` and closes the rendezvous.
3. **Join:** `pair` -> a `pending` room (create entry only) and `join.json` (stage `summary`),
   the inviter counted as PAIRED so we may pull its log -> `summary` once the log is here ->
   `confirm` signs the `join_request` with the host's pass, at the pass's own ts -> votes. The
   request names the `mode` of the confirmed summary: the joiner is admitted at the lower of it
   and the room's mode, so a later raise needs their opt-in.
4. **Joined (D7):** our key is a member in the replayed log, and either only the inviter had to
   vote or we pulled from another member after asking, and nobody admitted before us is missing
   from the summary we confirmed (else `confirm_again`: confirm again, or decline = leave).
   Only then does `rooms.json` say `member`; until then nothing is posted (D8).

## Decisions
- The pass binds a join to its code (log/rules/join_pass.py); a pass made before a code expired
  works until the code is revoked, so the join worker signs a `code_revoke` for each of our codes
  that ran out (`revoke_expired_codes`).
- Codes and their pass keys don't survive a daemon restart (D4): the list shows `open_here:
  false`; make a new code. `shortcut: persist sealed via secrets/ if people restart mid-invite.`
- The record is written straight after signing; the email is saved to `RoomSettings.sync_email`
  after that (never sent here). Any later confirm that goes through saves it too. A record still
  at `summary` whose signed request is in the log (a crash in between) is adopted as `requested`
  before confirm, decline or pairing act (`joiner/adopt.py`).
- Decline before joined deletes the room's folder only if it is directly in the rooms home and
  holds nothing but `log/`.
- A lost notify of our request isn't re-sent (shortcut: the inviter pulls us on the next prompt
  or link-up). That only heals inside the hour the inviter admits our node after pairing
  (`PAIRED_TTL_S`); past it, confirm says "Pair again with the code".
- Decline follows our own request in the log (`joiner/backout.py`): admitted and we are a member
  -> sign `leave` and mark the room `removed`; still pending -> keep the room (not a member, no
  posting) at stage `withdrawn`; none or denied -> forget it. `advance_all` settles a `withdrawn`
  room: admitted -> leave, denied or dropped -> forget. While the request is still pending only
  `confirm_join` takes it back to `requested` (same summary and Full trust checks as the first
  confirm, and refused if the signed request names a higher mode than the room has now); pairing
  or accepting an invite only pulls the log and refuses, so a cancelled request is never revived
  without a Join. Once it is settled, pairing settles it first and starts a fresh summary. So a
  vote can't admit a ghost this device can't leave, and a member of another device never leaves
  from here.
- Pairing again is allowed once we left (stage `left`) or the room is `removed`, but refused while
  our key is still a member in our log: "already a member of this room" if the membership is bound
  to this device or one of our requests was admitted, else "on another device". Confirm refuses the
  same way. A re-paired `removed` room keeps `earlier_status="removed"` in its record; declining
  restores that status instead of deleting the row and folder.

## Sub-packages
`host/` (create, codes, votes), `summary/` (what the joiner is shown), `joiner/` (pair, confirm,
decline, progress), `invite/` (invite by name: cards over rpc, passes, accept).
`invite_cards.py` keeps the received cards, for `invite/` and `joiner/`.

## Depends on
`membership.entry_signer`, `sync`, `pairing`, `log` and `log.rules`, `store`, `identity`.

## Locking
`deps.join_lock(room_id)` is a per-room re-entrant lock. `advance`, `advance_all`, `settle_withdrawn`,
`decline_join`, `confirm_join` and `start_join` hold it while they judge and write, because the
routes and the join worker run on different threads.
A `joined` record whose index flip to `member` failed is retried on every `advance`.

## Requests the rules closed
The log keeps at most one live request per person (`log/rules/README.md`, "Live requests"). One
closed by a newer request, or because we became a member without it (a reinstate), is `denied`
here with words that say so; a `withdrawn` one is forgotten. Cancelling gives a room we were
`removed` from its row back, and the admin reconcile then turns it into `member` if we are in.

## After we joined
`join_status` reads the room again for a record at `joined`; nothing new is stored. Member on this
device: `joined`. We left: `left`. Kicked, or our join no longer counts: `removed`. Our key is on
another device: `removed`, in other words. The room ended: `ended`. The room is gone from this PC:
an error.
