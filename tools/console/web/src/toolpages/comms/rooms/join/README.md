# join

Getting into someone else's room: the code field, an invite's buttons, the summary and the wait.

Public API: `index.tsx` (`JoinPane`, `JoiningPane`), `invites/` (`InviteActions`), `summary/` (the "what you agree to" screen, shared with opt-in).

Rules:

- A summary is shown or dropped, never swapped (`summary/summaryState.ts`); every tick belongs to the one on screen, and Join arms after 1.5 s.
- Only a click signs or cancels. No retry, poll, event or effect does.
- A late reply never moves the owner (`useStillHere`), and never replaces newer state (`summary/rounds.ts`).
- Every button that cancels goes through `cancel/useCancelJoin.ts`, which closes the pane only when the daemon says the join is gone.

Files: `code/` (the code pane and its field), `drafts.ts` (typed text kept across page switches), `JoiningPane.tsx`, `paneView.ts`, `StageView.tsx`, `WaitingView.tsx`, `SummaryStep.tsx`, `useJoin.ts`, `cancel/`.

Depends on `../nav`, `../shared`, `../create` (`isPlainEnter`), `../../../../rooms`, `../../../../api/rooms`, `../../../../state` and `../../../../ui`.
