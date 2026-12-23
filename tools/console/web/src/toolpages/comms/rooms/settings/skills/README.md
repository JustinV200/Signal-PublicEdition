# rooms/settings/skills

A room's skills in Settings, and approving them (U43 part D). `SkillsSection` (`index.tsx`) is the only export.

- `SkillRow.tsx` is one skill in the list; `AutoApprove.tsx` is automatic approval.
- `SkillReview.tsx` opens in place of the list, `useSkillReview.ts` reads it, `ReviewPane.tsx` draws every file with the review parts of `skills/` and holds Approve.
- `approveBlock.ts` (pure): Approve works only when every text file of the review on screen has been drawn to its last line, for a moment. What is sent is that review's digest.
- `skillWords.ts` (pure): a row's state in words, and the `Runs with` line.
- A `focus` of `skill:<name>` (the composer's `review` link) opens that skill's review.

Not built: importing a skill into the room and `Copy to my skills`, which wait for the server's `forRoom` import (U28 2b).

Depends on `skills`, `rooms`, `api/rooms`, `ui`, `rooms/nav` and `../form`.
