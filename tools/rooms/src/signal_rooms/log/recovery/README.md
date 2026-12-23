# signal_rooms.log.recovery

The owner's recovery code, recovery signatures and the spent-code rule (spec 7.7). Fills the
`Hooks.recovery` slot that `log/rules` leaves open.

## Public API (`from signal_rooms.log.recovery import ...`)
- `new_recovery()` -> `NewRecovery(code, commit)`: a 120-bit code (6 groups of 4, base32) and the
  `recovery_key` field for the log. The log holds only the public commit (the code itself
  is sealed on the PC by `membership/recovery_file.py` until saved).
- `parse_recovery_code(text)`, `derive_recovery_key(text)`: typed code -> bytes -> Ed25519 key
  (HKDF-SHA256). Accepts any case, spaces, dashes and 0/1/8 lookalikes; `RecoveryCodeError`
  otherwise.
- `recovery_commit(key)`: the `recovery_key` field. `sign_recovery(key, author, body)`: the
  `recovery_sig` field for a transfer, step-down or owner leave (it covers the whole body).
- `recovery_check`, `ROOM_RULES`: the hook, and the one wired `RoomRules` every unit imports.

## Rules
- A rotate's parent must come no earlier than the last rotate, transfer or succession.
- A use must sit on, or name, the entry that made its code. `voided.py` lists the owner's entries a
  use leaves out; `contested.py` says whether two uses stand side by side, which ends the room.
- Transfer, step-down and owner leave need a valid signature by the current recovery key.
- Spent code (`spent.py` has the full rule, `walks.py` the graph walk): a use below another
  use of the same code is refused, and if more than one use remains, all of them are refused
  and the room ends (nobody gains it). Only a rotate whose next recovery key is
  plainly bad (K, its author or its new key) is ignored; every other use counts, even one the
  rules will drop, so an honest mistaken use spends the code (members start a new room). A
  holder of a spent code can never take the room, only end it. A stolen owner key alone
  (code safe) is unaffected.

## Depends on
`log/rules`, `signing`, `checks`.

## Consumers
U13b (create shows the code), U14 (transfer, step-down, leave, rotate, the "you lost your code"
message), U10 (rotate cut-offs, already in state).
