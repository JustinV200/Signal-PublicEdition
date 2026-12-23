# mobile/chat

The phone page's Chat tab: the same agents and message stream as Home's chat (store's `agents` and `messages`, `POST /api/agent/send` through the store's sender, the `agents` package's tree, head, approval cards, thinking radar and live replies), laid out for a phone.

- `ChatTab.tsx`: the agent list (capped at a third of the screen; tap main or a manager to message it), the shown agent's head, its log with the desktop's day dividers (the approval cards are not in it: they are pinned in `Composer.tsx`), the `↓ N new` pill, auto-follow and the `chatSeen` mark (clears the tab's `N new`).
- `ChatRow.tsx`: the desktop's message frame (`messages`' `MessageFrame`: who and the time above the body, your messages a right-hand bubble), then the body (replies as markdown in the theme's text face, `(interrupted)` after one cut off), then the delivery: `sending…`, `sent` (also for a queued message), `done: …`, or a cross with `failed: <why>` and Retry.
- `Composer.tsx`: in thumb reach below the log: the waiting Allow/Deny cards pinned above the box (they scroll inside past 40% of the screen; known limit: the phone's question sheet covers the composer, so it covers these cards too until Hide), the quick asks `Brief me` (sends "brief me"; the reply lands here) and `What needs me?`, the message box, `Stop & send` (while the shown agent is mid-turn) and Send, all to the shown agent.
- `MessageBox.tsx`: the label, textarea and Send, props only; `Composer.tsx` and the Rooms tab's box both draw it.
- `chat.module.css`: the layout.

**Public API** (`index.ts`): `ChatTab`, `Composer`, `MessageBox`.

**Depends on:** `agents`, `api` (types), `empty`, `markdown`, `scroll`, `state`, `time`, `ui`, `messages` (`DateDivider`, `MessageFrame`), `mobile/nav`.
