# trading_desk.guards

Pure-logic order guards: every order passes `check_order` before the broker client sends it. Dataclasses in, a `Decision` out: no network, no Alpaca SDK, no stored state. Money is exact `Decimal`. Limit values come only from the read-only config `Settings`, and there is no API to change them.

## Public API

- `check_order(intent, state, settings) -> Decision`
- Inputs (defined in `data/`): `OrderIntent` and `BookState` (book + account snapshot read just before sending; no PDT fields). Every safety field is required, and money and sizes must be `Decimal`. Building either raises `ValueError` on anything that could loosen a cap: float or bool money, negative open cost/exposure/set-aside/buying power/order count, pot/day-open/peak equity <= 0, options level outside 0-3, a blank book or symbol, an `ev_pct` that is not a finite number or a `probability` outside 0-1 (bools refused), a zero-cost entry, `est_cost` below the notional, a fractional or notional option or short, a sell marked opening (selling to open is `side="short"`), or a short marked closing.
- **Trusted inputs:** the broker client computes `is_opening` from Alpaca's positions and `est_cost` in code from a live quote x qty plus fees, never from model output; every guard trusts both. `position_value` is the absolute market value held (Alpaca reports shorts as negative).
- **Closes:** the broker client must cap a closing order at the quantity held. Selling more than is held opens a short that these guards never see as one, so any excess goes through `check_order` as its own opening (`short`) order.
- `Decision`: `action` (`ALLOW`, `CLIP` or `REJECT`), `new_size` (on `CLIP`, in the intent's own unit), `reasons` (`Reason(rule, message)`), `trips` (`LimitTrip(limit, book, current, threshold, message)`, to text the owner once each), `halt_book` (drawdown tripped: set the book's halted flag), `is_sendable`.
- `pot_cap(state)`: the cap itself, for telling the decider how much it has left.
- Limit names: `DAILY_LOSS`, `DRAWDOWN`, `OPTIONS_PREMIUM`, `MARGIN_SHORT`, `ORDERS_PER_HOUR`.

## Rules

Closing orders (`is_opening=False`) always pass; book trips (daily loss, drawdown, orders per hour) are still reported. Opening orders are rejected by any of:

| File | Rule |
|---|---|
| `pot_cap.py` | Spec 7.2: cost <= min(buying power, pot + realized P&L - set-aside - open cost) |
| `margin_guard.py` | Spec 7.3: an open margin deficit blocks every entry; cost <= `buying_power` (capped at equity x `intraday_multiplier_max`), crypto <= `non_marginable_buying_power`, options <= `options_buying_power`; without margin (preset or equity < `margin_min_equity`) equity buys use cash only; no shorts under `margin_min_equity` |
| `preset_rules.py` | Spec 7.1: instruments allowed, options need account level 2+, EV/p threshold (strictly above; not on presets with `use_threshold` off) |
| `hard_limits.py` | Spec 7.17: daily loss vs day open, drawdown vs peak (both trip on reaching the limit), options premium, margin/short exposure (exactly at the limit passes), orders per hour |
| `check.py` | Unknown book, halted book, unsupported `[pdt] mode` (fails closed) |
| `data/` | Input types and their validation (`validation.py`), the `Decision` types |

A core order (`OrderIntent.is_core`, set only by the code core rebalancer) skips the EV/probability threshold and the max-per-position clip (its size is the configured core weight); every other rule, book trip and exposure limit applies, so a halted or loss-limited book gets no core buys while its trims (closes) still pass.

Then `sizing.py` clips an order over max per position (`max_position_pct` of equity, less what's already held in the symbol), rounding down to whole contracts, whole shares (if an equity order was whole), 9-place fractions (crypto always) or cents. Nothing left means reject. Last, the options-premium and margin/short limits are checked on the order at the size it would be sent, so a proposal rejected by another rule never raises an exposure trip.

## Depends on

`trading_desk.config` (`Settings`, `Book`, `Preset`, `RiskLimits`, `PdtRule`).
