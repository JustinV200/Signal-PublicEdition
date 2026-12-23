# membership/join/joiner

The joiner's side: `record.py` (`join.json`), `folders.py` (the pending room folder), `start.py`
(pair, register the room), `confirm.py` (summary hash, Full trust tick, email, sign the request,
take back a cancelled one), `adopt.py` (pick up a request signed but not recorded),
`decline.py` (picks leave, withdraw or forget from our own request) and `backout.py` (does it,
and settles a `withdrawn` record; a re-paired `removed` room is restored via `earlier_status`),
`progress.py` (status, D7 and `advance`). See `../README.md`.
Every step that judges and then writes takes `deps.join_lock(room)` (see `../README.md`).
