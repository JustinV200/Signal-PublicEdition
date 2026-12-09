# trading_desk.agents.triage

Haiku triage (spec 7.5): one call per drained flag batch that decides whether the Opus decider should look, and optionally asks for cadence raises and KG takeaways.

## Public API

- `await triage(flags, held, models, log, *, run=run_agent, clock=...) -> TriageResult`. No flags means no call. Flag fields are code-written; news headlines go through `frame_untrusted`.
- `TriageResult(escalate, reasons, cadence, kg_writes, is_fallback)`; `CadenceRequest(symbol, until)`.
- `apply_cadence(result, watcher) -> list[str]`: calls `Watcher.add_symbol`, returns refusals to log.

## Rules

- Model output: `escalate` (bool, overall), `reason`, `cadence` (`{symbol, minutes}` items), `kg_writes` (strings). Malformed items are dropped.
- `reasons` and `kg_writes` are model text written after reading untrusted headlines. Fine to log, but they must go through `frame_untrusted` before reaching Opus or the KG.
- Cadence symbols must be in the batch's flags or the held list (matched via `symbol_key`); minutes are clamped to 5-240.
- `UsageExhausted` propagates (the daemon runs usage-out). Any other `AgentError` is logged and returns a fallback result (`is_fallback=True`, so the daemon doesn't take it as proof the allowance is back) with no escalation, unless the batch had a flag of priority >= 80 (e.g. near stop): then it escalates, so a failed triage never hides it from the decider.
- The daemon owns the timer: `[cadence] triage_batch_seconds` (market hours) or `overnight_triage_seconds`. `kg_writes` are returned only; the KG arrives in M2, so the daemon logs them.

## Depends on

`trading_desk.agents.runtime`, `trading_desk.watcher`, `trading_desk.broker` (`symbol_key`).
