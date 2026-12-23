# rooms/optin

Opting in to a room's higher mode. Public API: `OptInCard` (a "needs you" card) and `OptInPane` (the `optIn` place).

The pane shows the shared summary (`join/summary`) and, for Full trust, what the daemon says agents on this PC may do with files. `Opt in` sends `{room}/opt-in {summary, trustConfirm}`: the hash of the summary on screen and your own tick. The console then asks on this PC's desktop. `Not now` only hides the card.

Depends on `rooms`, `api/rooms`, `ui`, `join/summary`, `shared`, `settings/form` and `nav`.
