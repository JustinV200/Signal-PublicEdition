# questions

The question dialog (m2 D8, ds2 section 6): an agent asks the owner something and the answer goes back through `POST /api/question/answer`. Non-modal, in four places: Home's pinned stack (new shell: inline, in flow under the approval cards, covering nothing; its foot sticks to the bottom of Home's scrolling body, except that under 860px a foot holding the room mark's note scrolls with the question), docked bottom right of `main` (Settings, tool pages; a tool page lifts it above its chat strip with `--dock-lift`, which the frame sets), and a full-width sheet above the phone's tab bar on every tab.

- `QuestionCell.tsx`: wrap the row the dialog docks to; `dock` is `desk`, `phone`, `inline` (Home's pinned stack) or null.
- `QuestionDock.tsx`: reads the store, shows the first open question or, while hidden, the strip, and keeps a `role="status"` live region that says each arrival once. `QuestionStrip.tsx`: the hidden strip with Show.
- A question with a `room` is from a room's agent: it is named `the room agent` everywhere, with no agent to open; an own question from a marked agent (or one not in the tree) says to answer it here or on the phone (`agents`' `cardNote`); `dialog/RoomNotice.tsx` says the answer is not an approval and the whole room sees it, then the room, whose agent and any note on their own lines; its button always reads `Answer the room` and is the only thing that sends, nothing starts picked, a failed send shows fixed words, and an ask that repeats a question's text can only be skipped; its text is drawn with `roomText` (the answer sends the original).
- The owner's own questions come before rooms' (`openQuestions`). Picks are kept when another question goes first. Whenever the question on screen changes to another, the new dialog ignores clicks and keys for 1 s.
- On the phone, on every tab, a room's question never opens by itself: it is a strip until Show (the strip's, or its row in Home's Needs you), and Hide makes it a strip again (`sheetRule.ts`). Own questions still go first. When an open sheet goes or changes, clicks and Enter on what it covered are ignored for 1 s (`QuestionCell`, `swapGuard.ts`).
- `picks.ts`: the pure pick logic (the recommended option starts picked except in a room's question, pick-one or pick-any, Other's text, the answers keyed by question text, the `Answer: ...` label). `words.ts`: the time left, the strip, the phone's Needs you row and the asker's name.
- `dialog/`: `QuestionDialog` (owns the picks, so Hide and Show keep them), its header, fieldset and buttons, `useAnswer` (the POST and the store's marks) and `questionKeyHandler` (Esc hides, never skips; Up/Down; Enter).

Esc and Hide never skip; only the Skip button does. A question answered anywhere else leaves every page at once (`question_resolved`) and leaves a Note in the asker's conversation. The 15-minute countdown is client-side from the event's `at` (the daemon's default timeout; see `api/questions`).

Known limit: two questions with the same text in one own ask share one answer key (a room's such ask can only be skipped), and two options with the same label in one question share one key (the daemon keys by text and label too).

Public API: `index.ts` (`QuestionCell`, `askerName`, `questionNeedWords`). Depends on `api`, `state`, `time`, `ui`, `input` and `agents`.
