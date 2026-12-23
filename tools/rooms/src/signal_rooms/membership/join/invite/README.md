# membership/join/invite

Invite a person by name (U13b-3, spec 7.7 "Join", D12). The invitee must already share a room S
with the inviter; the card and the pass request travel as `rpc` frames in S (sender is a MEMBER
there, link-authenticated), through the router `SyncEngine.register_rpc` owns (no frame type of
its own).

## Public API
- `invite_people(deps, room) -> list[person]`: members of our other rooms with a bound node, not
  in this room and not us (first shared room by name wins).
- `invite_person(deps, keys, room, invitee) -> {"invite", "delivered"}`: signs the `invite` entry
  with a fresh pass key (kept in `InviteKeys`, memory only), then sends the card.
- `accept_invite(deps, invite)`, `decline_invite(deps, invite)`. The cards themselves are
  `../invite_cards.py` (`describe_cards`), which the joiner flow also uses.
- `register_invite_rpc(deps_for, keys, register)`: the two rpc methods below.
- `InviteKeys` / `InviteKey`: the memory-only pass keys (published as the `invites` component).

## Flow
1. Inviter: `invite` entry (expires in 24 h, commits the pass key's public half) -> rpc
   `invite_card` to the invitee's node in S.
2. Invitee handler `invite_card`: refused unless `inviter_node`/`inviter_identity` are the
   link-authenticated sender, the create entry hashes to the room, the expiry is in the future
   and at most 24 h away, and we don't know the room (one we are only reviewing is allowed).
   Stored in `<state>/invite_cards.json` (at most 32).
3. Invitee accepts: rpc `invite_pass` -> the inviter checks the sender is the invitee, the key is
   unexpired, the invite is placed in its log and its author can still invite, signs the pass
   over (room, invite, sender key, sender node, now) and counts the node as PAIRED.
4. `start_join(Invitation(via="invite", ...))`: the normal flow (summary, confirm signs
   `invite_accept` at the pass's ts, members vote).
5. Every card for the room is dropped when a join request is signed, by code or invite (or one
   card on decline). Until then, cancelling the review keeps it, and accepting again gets a new
   pass.

## Decisions
- Passes stop when the inviter's daemon restarts or after 24 h (D4); nothing is persisted.
- The invite adds no one: accepting needs the inviter online, then the usual vote runs.
- rpc methods inherit the router's policy: the room S must be live for both sides.

## Depends on
`membership.entry_signer`, `membership.join` (deps, joiner, summary), `sync` (rpc), `pairing`,
`log.rules`, `store`, `wire`, `sidecar`.
