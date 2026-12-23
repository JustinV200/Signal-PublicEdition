# rooms/agent

The room agent's panel (U42 part D).

Public API (`index.ts`): `AgentThread` (`ThreadProps` plus `blockedWhy`, `ownerBlockedWhy`, `warnings`, `clearElsewhere`, `isStale`), `WarningLine` (`{ warning, repoName }`), and for the composer `buttonReasons(facts)`, `ButtonReasons` and `clearQuestion(room)`.

Inside:

- `AgentThread.tsx` reads the thread, the `agent` part and the members, and puts the running asks and `warnings` at the end of the log.
- `AgentHead.tsx` and `PayerWords.tsx`: model, thread fill, last Compact and Clear, whose PC runs asks (as the daemon's payer rules), the last error.
- `AgentButtons.tsx` and `buttonReasons.ts`: Compact and Clear, one action for the pair, no `Retry`.
- `WorkingLines.tsx`: from `useRoomWorking` only, never the part's own `asks`, and hidden without presence.
- `AgentEmpty.tsx` says why a thread may be empty.

Rules: nothing says the agent is idle, allowed or finished when it couldn't be checked; a person is drawn only by `SaidName`.

Depends on `api/rooms`, `ui`, `empty` and, inside rooms, `thread`, `said`, `act`, `chat`, `live`, `look` and `words`.
