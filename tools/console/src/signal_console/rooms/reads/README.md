# rooms/reads

The page's reads: asks the daemon, shapes the replies with `rooms.shapes`, and says which call is required and which is an extra. A daemon that is down fails the whole read. The extras of a list, and of an open room's head and parts together, are limited as `calls/limits.py` says.

The one rule for "couldn't check": a reply that isn't whole counts as a failed read, whoever asked (`calls/whole.py` says per route what whole means). A failed required read fails what needed it, in words. A failed extra gives an `UNKNOWN` answer: a field made from it holds its empty value and is named in `unchecked`, both by `checked` and `page_json` (`calls/answers.py`). Reads never write `unchecked` themselves.

The lists made of members' own text (`MEMBER_FED` in `calls/whole.py`) are the exception: one odd row, a cut or a full page there leaves the good rows in place, and the answer isn't known, so the field is named. A new route with such a list goes in that table and is read with `get_list` or `maybe`; `get` refuses it.

A new route needs its row in `WHOLE`, its good reply in `tests/fakes/rooms_full.py` and its line in `tests/fakes/rooms_costs.py`; `test_checked.py` then answers it badly in every way. In its row, ask for each key whose loss would read as none, off, zero or good news.

- `calls/`: how the daemon is asked, imported as `reads.calls`:
  - `room_reads.py` `RoomReads`: one call per (path, fields) per request, each reply checked; `get`, `get_list` and `view` are required, `maybe` and `maybe_index` are extras. `limits.py` `ExtraLimits`: 4 s an extra, 3 in flight per path, 10 s in all.
  - `whole.py` what a whole reply holds, per route; `patterns.py` the small checks it uses; `fits.py` finds the first misfit and sifts the lists members feed.
  - `answers.py` `Answer`, `checked`, `page_json`; `replies.py` reply readers and `together` (a failure stops the other reads).
- `features.py`: what an extra answers while the daemon has no such route yet.
- `listing.py`, `list_row.py`: the room list, held 2 s in `service.listing_hold`.
- `head.py`: a room's head.
- `dms.py`: direct messages from `/dm/list`: the list's rows and requests, and the head of a DM. A client that may not ask (the phone's) gets none.
- `detail.py`: the part names and their readers, in `people_parts.py` and `work_parts.py`.
- `thread.py`: a page of the chat or agent thread.
- `lookups.py`: settings, people, tools, join, summary, skill, preview and the Advanced facts.

Public API: `signal_console.rooms.reads` (`read_listing`, `read_head`, `part_readers`, `PART_NAMES`, `read_thread`, `RoomReads`, `together` and the `read_*` lookups). Depends on `signal_console.rooms` and `signal_console.rooms.shapes`; never on `server`.
