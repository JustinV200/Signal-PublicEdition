# agents/approval

The Allow/Deny cards (spec 7.4), inside the `agents` package; the desktop and phone Chats share them.

- `ApprovalCard.tsx`: one card (the asking agent, the tool in words, `Working in` (the repo), what it wants to do) with Allow and Deny. The first answer, here or on the other page, wins, and the card goes when its `approval_resolved` arrives. A stale card (the call already ended) says the answer wasn't used. An optional `note` (the room mark's `cardNote`) sits above the buttons.
- `toolWords.ts`: `toolWords(tool)`: `mcp__mail__send` as `Mail: send`; any other name as it is. Pure; exported through `index.ts` so the Sessions page words its `Approve or deny:` line the same way.
- `ApprovalList.tsx`: every waiting card, whichever agent asked.
- `approval.module.css`: the card, warm and rounded after the Quiet Desk direction. Under 720px a one-line summary (who asks and what) and then Allow and Deny come first (CSS `order`), so they're in the card's first visible rows when the new shell's Home caps the pinned row and the rest scrolls inside it.

Public API: `index.ts` (`ApprovalCard`, `ApprovalList`, `toolWords`). Depends on `api`, `state`, `ui` and the `agents` package's `StateLabel` `useAgentCall` and `mark`.
