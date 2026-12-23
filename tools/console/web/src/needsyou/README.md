# needsyou

Home's Needs you list: the brief's open, awake waits, each with inline answer controls, plus bulk Done and Snooze. An answer goes back to the agent that logged the wait, or is kept in the brief (server side: `tools/console/src/signal_console/needs_you`). Everything reads in words plus a shape, never colour alone.

- `NeedsYouSection.tsx`: the region (head with the count and snoozed words, Select all, Hide / Show (`aria-expanded`, `aria-controls` the list), the read error, one result line with Undo, the rows, `Show N more`). With nothing waiting and no result it renders only an empty `role="status"` live region.
  Props: `className` and `isFolded` (Home folds it to the head line while a manager or subagent is shown; Show opens it until another agent is shown, never kept). Hide in Main's view is the kept choice.
- `NeedRow.tsx`: one wait (checkbox, `◆ W12` and title, `from <who>` and age and priority, detail, the answer controls with the `outside text` tag beside them, `Not answered: <words>`).
- `answer/`: the one set of answer controls, used by Home and the Job hunt page's questions. `AnswerControls.tsx`: Yes / No, one button per choice (2-4), a Select and Send (5-6, `ChoiceSelect.tsx`), a text box, a longer text box (Enter sends, Shift+Enter adds a line) or a date picker with Send (`TypedAnswer.tsx`), `Mark done`, or `Done` for no ask; `Decline to answer` after them when the ask takes it.
- `BulkBar.tsx`: `N selected`, Done, Snooze (1 hour, 8:00, a week) and Clear.
- `ResultLine.tsx`, `useResultLine.ts`: the result words (clears after 20 s); `useHidden.ts`: Hide, kept in `localStorage["signal.needsYou.hidden"]` (a temporary fold starts hidden and isn't kept).
- `words.ts`: the pure words (`headWords`, `whoWords`, `priorityWords`, `answerResultWords`, `bulkResultWords`, `snoozeLabel`).
- `feed/`: `useNeedsYouFeed()` (mounted once, in the shell: reads on mount, every 15 s while visible, on the Refresh tick and when the page returns), `useNeedsYou()` (reads the last data), `refreshNeedsYou()` (reads now).

Public API: `index.ts` (`AnswerControls`, `ResultLine`, `useResultLine` (the Job hunt page's questions reuse them), `NeedsYouSection`, `useNeedsYouFeed`, `useNeedsYou`, `refreshNeedsYou`). Depends on `api`, `agents`, `kept` (a half-typed answer survives leaving the page; `about` says what the request said), `state`, `time` and `ui`.
