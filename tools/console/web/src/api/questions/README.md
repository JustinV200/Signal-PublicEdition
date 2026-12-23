# api/questions

The question dialog's side of the console backend (m2 D8), inside the `api` package.

- `types.ts`: the `question` and `question_resolved` events' shapes (`QuestionEvent`), and the two timing constants (`QUESTION_TIMEOUT_MS`, the daemon's 900 s default, and `QUESTION_STALE_MS`, 930 s, after which a question is hidden).
- `parse.ts`: `parseQuestionEvent(name, value)` (null for another event's name; throws without an id or without any usable question; an unknown outcome reads as `cancelled`). `api/parse.ts` hands those names to it.
- A question's `room` (`{id, name, ask, note, askerId, askerKey}`) is null unless a room's agent asked; the bridge's `fromRoom` or any one of those wire fields with text is enough to set it.
- `answer.ts`: `answerQuestion(id, answers | null)` (`POST /api/question/answer`; null skips) resolves true when taken and false when the question had already ended.

The event shapes are the console bridge's: `tools/console/src/signal_console/agents/bridge/README.md`. Public API: `api/index.ts` re-exports this folder's `index.ts`. Depends on `client` and `parseFields`.
