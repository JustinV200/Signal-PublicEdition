# code/bundle/transfer

The member-to-member flow of WIP bundles; see `code/bundle/README.md` for the whole picture.

- `service.py`: `WipService`, the one thread that handles jobs, snapshots, offers and prunes.
- `handlers.py`: `register_handlers` (`wip_offer`, `wip_chunk`, `rebuild_wip`); they only queue jobs.
- `outgoing.py` (`Outbox`), `incoming.py` (`Intake`): the sender and receiver sides.
- `triggers.py`: when a repo is due. `pruning.py`: refs of members who may no longer share.
- `link.py`: `ask`, `rpc`, `fetch_bundle`. `jobs.py`: the queue. `peers.py`: who may take part.

The linked repos are read through `code.repos.links_in_force`, at every tick for every room (also
closed ones, so a reset is saved).

A cached bundle remembers the link (rules included) and the mode agreement it was made under. It is
offered or served only while both are unchanged, checked at each send and each `wip_chunk`, and
dropped at the next tick otherwise. So a restarted service serves nothing until it has snapshotted.
Depends on `choices`.
