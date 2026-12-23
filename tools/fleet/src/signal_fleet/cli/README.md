# cli/

The `fleet` commands and every word they show.

## Public API

- `main.run(argv, make_context)` and `main.main()`; `context.Context` is what a command works
  with (paths, net, programs, `say`, `ask`), so tests and the rehearsal pass their own.
- `old_side`, `new_side`, `undo`, `status`, `check`: one module per command or group.
- `ops/`: what `move/` calls on each PC (`Departing`, `Receiving`, `NewInbox`).

## Depends on

Every other package. `check.py` also imports `payload.walk`, `machine.proof` and
`machine.on_demand`, which those packages don't export.
