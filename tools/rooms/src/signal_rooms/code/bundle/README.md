# code/bundle

Shares each member's work in progress (the U34 snapshot) as one-commit git bundles over iroh.

## Flow

1. Every 3 minutes (and on the member's own intent, a push, or `nudge`) the service snapshots
   each linked repo, bundles `refs/signal/wip/<own fp>` (one commit on its base, at most 50 MB)
   and sends a `wip_offer` rpc to every online full-trust member.
2. The receiver's handler only queues a job (inbox thread, no git, no sending). The service
   thread re-checks the sender, pulls the bundle with `wip_chunk` rpcs (sha256 and size checked),
   checks the header and stores the commit **only** at `refs/signal/peers/<sender fp>/wip`, then
   runs the conflict check (`code.conflicts`).
3. A missing base: fetch the remote (once a minute), else send `rebuild_wip {repo, have}`. The
   sender snapshots on `have` into `refs/signal/rebuild/<peer fp>` (its own WIP ref never moves)
   and offers that to that peer alone.
4. Peer refs are deleted (every 30 s) for anyone who left, was kicked or fell below full trust,
   and for everyone when we fall below it.

## Wire shapes (exact keys, members only, both sides at `full_trust`)

- rpc `wip_offer {repo, commit, base, size, sha256}` -> `{status: "queued" | "no_repo"}`. No ref
  or member field: the target ref comes only from the authenticated sender.
- rpc `wip_chunk {repo, commit, offset, length}` -> `{data: <base64>}`, served only from the
  room's `wip_out` folder (512 KB chunks).
- `rebuild_wip {repo, have}` -> `{}`.

Names inside a bundle are never used; the fetch is by object id. Every git call goes through
`code.git` (hooks off).

## API

`WipService(engine, state_dir, identity_key)` (`run(stop)`, `run_once(now)`, `nudge(room_id)`,
`warnings()`), `register_handlers(engine, service)`, `Offer`, `BundleError`, the constants.
Subpackages: `repo/` (git work on one clone), `transfer/` (the member-to-member flow).

Depends on `code.git`, `code.snapshot`, `code.conflicts`, `code.repos`, `sync`, `wire`,
`checks`, `identity`, `paths`, `store`.
