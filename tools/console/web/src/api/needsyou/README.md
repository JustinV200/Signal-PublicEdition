# api/needsyou

Home's Needs you list and its routes, inside the `api` package (server side: `tools/console/src/signal_console/needs_you` and `server/routes/needs_you`, door local).

- `types.ts`: `NeedsYouData`, `NeedItem`, `Ask`, `AnswerReply`, `BulkReply` (camelCase).
- `parse.ts`: `parseNeedsYou` (a row without a seq and a ref is dropped; an ask with an unknown type, or a choice with fewer than two string options, reads as null), `parseAnswerReply` and `parseBulkReply` (an unknown outcome throws `unexpected reply`).
- `requests.ts`: `getNeedsYou`, `answerNeed(ref, value)`, `markNeedsDone(refs)`, `snoozeNeeds(refs, preset)`, `undoNeeds(op)`.

Public API: `api/index.ts` re-exports this folder's `index.ts`. Depends on `client` and `parseFields`.
