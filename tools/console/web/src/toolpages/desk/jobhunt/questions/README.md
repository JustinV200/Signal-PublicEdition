# jobhunt/questions

The Job hunt page's `Needs your answer` section: the form questions job runs couldn't answer from profile.md, one card each (applications that asked the same thing share a card).

- `QuestionsSection.tsx`: mounted under the run line. Reads `GET /api/tools/jobhunt/questions`; shows nothing when there is nothing to answer, its words when the edition has no questions CLI, or the error with Check again. Holds the retry line (`N applications will retry on the next run ...` with `Retry now`) and the result line.
- `QuestionCard.tsx`: who asked (each with `Skip this application`, confirmed in place), the question as quoted `outside text`, what the form listed, and the shared answer controls. A refusal reads `Not saved: <words>`.
- `ConflictDiff.tsx`: profile.md already has a different answer: both lines as text, `Replace` (resends with `replace: true`) or `Keep the old answer`.
- `useQuestions.ts`: the read and the two writes (`POST .../answer {id, value, replace}`, `POST .../skip {url}`). Each write replaces the view with the reply, sets one result line and calls `refreshNeedsYou()` so Home drops the matching wait.
- `parseQuestions.ts`: the boundary parser (also reads a 409's `{old, new}`); `questionsWords.ts`: the pure words.

Reuses `AnswerControls`, `ResultLine`, `useResultLine` and `refreshNeedsYou` from `needsyou`, `useRunNow` and `runButton` from the page, and `noRunReason` from `settings/settingsWords.ts`. Question text, options, company and title come from job sites and render as text only.
