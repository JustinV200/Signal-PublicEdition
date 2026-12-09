# trading_desk.guards.data

The plain data the order guards read and return. Internal to `trading_desk.guards`, which re-exports it; other packages import from `trading_desk.guards`.

## Public API

- `OrderIntent`, `BookState` (`inputs.py`): frozen inputs, validated on construction by `validation.py`. Anything that could loosen a cap (float or bool money, negative open cost or exposure, an est_cost below the notional, a fractional option or short, a side that contradicts `is_opening`, a blank symbol, a non-finite or bool `ev_pct`/`probability`, a probability outside 0-1) raises `ValueError`.
- `Decision`, `Reason`, `LimitTrip`, `ALLOW`, `CLIP`, `REJECT` (`decision.py`).

## Depends on

Nothing outside the standard library.
