# state/questions

The questions slice of the store (`AppState.questions`; m2 D8), inside the `state` package. The desktop and phone pages share it.

- `types.ts`: `QuestionsState` (the `waiting` queue, oldest first; `sendingIds` answers in flight from this page; `staleIds` answers that came back `answered: false`; `isHidden`, collapsed to the strip; `shownIds`, the questions the owner tapped Show for, emptied by Hide) and `QuestionAction`.
- `reduceQuestions.ts`: `reduceQuestionEvent` (a `question` is added once per id, since the live view replays them; `question_resolved` removes it and returns a `Note` for the asker's conversation (Main's for a room's question) unless this page answered it or already showed the stale alert) and `reduceQuestionAction` (sending, stale, closed, hidden). Hidden resets when the queue empties.
- `noteWords.ts`: `resolvedNoteText`, the Note's words. They name the question (its header, else its text cut at 60 characters), since the event carries no answer text.
- `selectors.ts`: `openQuestions(questions, now)` drops a question older than 930 s and orders the rest: own, then shown rooms', then other rooms'.

`reducer.ts` calls it. Depends on `api`, `time` and `ui`. `roomText` (marks and cuts a room's text for drawing) is public for the dialog.
