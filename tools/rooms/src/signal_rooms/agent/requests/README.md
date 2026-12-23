# signal_rooms.agent.requests

A room agent asks another member's PC for help. The runner's answer may end with up to 4
`signal-request` blocks; its PC posts each as a signed `request` item, the member asked runs it
and posts a signed `help` item, and the runner's agent runs once more with the results. The items
are the state: no rpc, no state file.

- Who asked and who helped is the key that signed the item (`chat/agent/counting.py`).
- A helper runs nothing unless its owner turned on tool picks or room full auto for the room, and
  the run gets exactly that. Sessions' `request` lane frames the text as data.
- One request runs at most once. A kick, a Clear, a changed pick or a lower mode stops the run.

Public API: `split`, `Block`, `Asking`, `final_id`, `Helper`, `help_id`, `FAILED`.

Accepted limits: a request waits for normal sync; first come, first served (sessions' limits); one
round of requests per ask; the whole room sees requests and results; the helper isn't asked per
request (its picks are the permission); a rooms restart there ends a running request; a member can
lie in their report or result; an offline helper back within 15 minutes may run a request nobody
waits for any more.
