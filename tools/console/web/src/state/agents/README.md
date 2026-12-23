# state/agents

The agents slice of the store (`AppState.agents`; spec 7.1-7.4, 7.16), inside the `state` package. The desktop and phone pages share it.

- `types.ts`: `AgentsState` (the daemon's tree, `daemonUp` (whether the daemon answers; null before any word), full auto, `streams` mid-reply by `agent|messageId|part`, waiting `approvals`, the composer's `target`, null for main) and `LiveStream`.
- `reduceAgents.ts`: `reduceAgentEvent(agents, event, now, isFinished)`: the tree (a removed target falls back to main), the daemon's up/down, full auto, `delta` (appends) and `streaming` (replaces) unless the part already finished, an approval card (one per id, since the live view replays them) and its removal on `approval_resolved`. `finishStream(agents, key)` drops a part once its finished `message` arrives, so the message replaces the streamed text.
- `selectors.ts`: `findAgent`, `askerName` (an approval card's asker: `An agent` before the tree), `targetAgent` (the target, else main), `chatTailKey` (the log tail for scroll following: streamed text length and approvals), `agentFix` (`start` for main whenever it isn't running, `restart` for a manager in `error`), `isRowFor` (a chat row's agent; rows naming none are main's) and `streamsFor`.

`reducer.ts` calls it for the agent events and for each `message` carrying a stream key. Depends on `api` only.
