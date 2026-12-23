# files/transfer

Makes a member's room folder follow the room's file manifest (spec 7.9, U23). The disk steps (`disk.py`, `place.py`, which room skills also use) depend on `files` only; the rest also on `sync`, `wire`, `sidecar` and `paths`.

## Public API

- `from signal_rooms.files.transfer import ...`: `PlaceRefused`, `copy_verified`, `disk_rel`, `make_parents`, `matches_record`, `remove_old_temps`, and `TransferRunner(state_dir, syncs, engine)` (`tick_all(stop)`, `index`, `progress`), `ServeIndex`, `Progress`, `chunk_registration(index)`.
- `from signal_rooms.files.transfer.open_file import ...`: `resolve_for_open` (raises `OpenRefused`), `launch_open`, `launch_show`. Nothing that could run is opened, only shown.
- `from signal_rooms.files.transfer.place import ...`: `place_version`, `rename_in_place`, `repoint`, `remove_path`. Each takes `FileSync.lock` itself.

## Disk rules

Every write goes through `safe_room_path`, parents are made one `os.mkdir` at a time, the temp is `.signal-part-*` (exclusive create), `os.replace` swaps it in, and what is recorded is the spelling on disk (so case never ping-pongs). No links, no exec bits. On Windows a placed file gets the Mark of the Web (best effort).

A local edit is never overwritten: the target is checked before the copy and again right before the swap. The record takes a stat from before the step's last move, so an edit made just after it is seen by the scanner.

Bytes that are a conflict's losing side are replaced or removed only once their copy is on disk (`check_saved`: "keeping the other version first"), and whatever a step replaces or removes is kept first (`files/conflicts/replaced.py`). A copy the room no longer has is removed if untouched.

A crash mid-copy leaves a temp behind; `remove_old_temps(folder)` deletes ours once they are a day old.

## Following the room

Once a second, per room (`runner.py`): copy the records, manifest and retired conflict copies under `FileSync.lock`, refresh what we serve, plan one step per path (`plan.py`). Then rename and repoint; place what this disk can supply, conflict copies first (a whole part, or our own file with the same content); fetch the rest for all rooms together, placing each file as it arrives; remove last, never while a place still needs that content. A refused or failed step is a note on the path and is tried again after 60 s. A kicked or departed member serves and fetches nothing, and its parts are deleted when it is no longer a member.

`fetch.py` sends one `chunk` request at a time (6 s timeout, 3 s of new requests per tick). The wanted file asked longest ago goes first, to the member with the fewest failures in a row, then the fastest. A request is sized to what that member sends in about 3 s (16 KiB to 512 KiB). A member that gives nothing rests 2 s, doubling to 60 s (for every file if unreachable, else for that file), until its link returns. Parts are `<state>/rooms/<id>/transfer/<sha256>.part` (`parts.py`), one per content whoever sent the bytes, hashed when whole; a wrong one starts over. Only members at Full trust are asked. A file is fetched only while what all offered files still lack, plus the largest copy, leaves 5 GB free on both disks (`space.py`). An empty folder where a new file goes is removed.

## Serving

The wire `chunk` type: request `{sha256, offset, length 1..524288}`, reply `{sha256, offset, data}`. Only Full trust members of a live room may ask, and we serve only files in the sync record whose size and mtime still match. Sync handlers run under `room.lock` and the scanner takes `FileSync.lock` then `room.lock`, so the chunk handler never takes `FileSync.lock`: it reads the `ServeIndex` the transfer thread rebuilds.

## Accepted limits

- A member who sends wrong bytes on purpose can keep a file from arriving. Kick them.
- One request at a time: a slow holder slows the others down, but never stops them.
- A link that can't send 16 KiB in 6 s delivers nothing.
- Big files that don't fit together above the 5 GB may keep each other waiting; the row says so.
- An edit saved in the instant between the last look and the swap is overwritten.
- A part damaged by a crash makes the member who sent its last bytes rest 10 minutes for that file.
