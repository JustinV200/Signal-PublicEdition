# code

The code feature of a room. Packages:

- `git/`: the one git runner every code unit uses (hooks and fsmonitor always off).
- `repos/`: local clones linked to a room, and the rules for what may leave this machine.
- `snapshot/`: the WIP snapshot builder (one filtered commit on the merge-base, in `refs/signal/wip/`).
- `conflicts/`: WIP conflict checks (merge-tree, nothing written).

- `bundle/`: WIP bundles to and from peers (offer, chunks, rebuild, prune).
- `ask/`: ask another member's agent about their current code (a filtered, read-only copy).
- `share/`: a member's agent shares a file from a linked repo into the room.
- `intents/`: what members say they are working on, and the overlap check. `announce/` (one level
  up) posts ours.
