# rooms/notify

Desktop notifications for the `room.notice` events, in the console window (design spec section 17).

Public API (`index.tsx`): `useRoomNotices()` (mounted once, in the shell; the phone doesn't use it) and `NotifyLine` (the Advanced slot's permission line).

- A title is only the console's words. Each body line starts with the console's own words, and a member's name, text or paths come last (`noticeWords.ts`).
- None for the room the owner is looking at. A click opens the room; nothing is written from a notification (`raise.ts`).
- With the window closed there are none; the brief has the important ones.

Depends on `../nav`, `../../../../api/rooms`, `../../../../rooms`, `../../../../state` and `../../../../ui`.
