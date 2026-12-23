# api/agents

The agent side of the console backend (spec 7.1-7.4, 7.16; plan D8, D14), inside the `api` package.

- `types.ts`: the agent events' shapes (`tree`, `full_auto`, `throttled_mode`, `daemon`, `delta`, `streaming`, `approval`, `approval_resolved`, as `AgentEvent`), the tree's nodes in camelCase, `Appearance` and `SendMode`.
- `parse.ts`: `parseAgentEvent(name, value)` (null for another event's name; throws on an event missing the fields it is keyed on), `parseReplyFields` (a `message`'s `agent`, `interrupted` and stream key), `streamKeyOf` (`agent|messageId|part`, what a finished message replaces its streamed text by) and `parseAppearance`.
- `mark.ts`: `parseRoomMark` (only an explicit `room_mark: null` reads as `unmarked`; a missing key or odd value is `unsure`), `parseNeedsOwnerAt` (the time exactly as sent) and `mayHoldRoomText`. Tree nodes carry them as `mark` and `needsOwnerAt`.
- `requests.ts`: `sendToAgent({text, agent, mode})` (`POST /api/agent/send`; a null agent is main), `clearAgent`, `restartAgent`, `startMain`, `answerApproval` and `getAppearance`, through `client.ts`'s shared `request`.
- `ownerStart.ts`: `ownerStart(body)` and `ownerStartResult(id)`, the PC-only start of a manager without the room mark. One POST each; the outcome is a `reply`, `refused` (400, 403, 409: this call started nothing) or `unsure`.
- `treeRequests.ts`: the routes behind Home's tree: `getCloseCheck`, `closeAgents(ids, onlyInactive)`, `setPinned`, `noteOpened` and `markRead(agent | null)`. Tree nodes also carry `activity` (`active` or `inactive`, null for main), `idleSince`, `pinned` and `unread`.
- `transcript.ts`: `getTranscript(agent, sub, {after|before})` (`GET /api/agents/{agent}/subagents/{sub}/transcript`, local door only) and `parseTranscript`: entries (prompt, text, tool call, tool result) as text with control characters stripped; unknown kinds are dropped.

The event shapes are the console bridge's: `tools/console/src/signal_console/agents/bridge/README.md`. Public API: `api/index.ts` re-exports this folder's `index.ts`.
