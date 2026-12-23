# mobile/shell

The phone page's frame. `MobileApp` mounts the desktop's store (same login, event stream and backoff) and the phone navigation, then gates on the session: `mobile/signin`'s `PhoneSignIn` on 401, nothing while checking, otherwise `MobileShell`.

- `MobileShell.tsx`: the status lines, the open tab in one scroller, then in thumb reach Chat's message box (on Chat), the result strip for a voice button (on Voice) and the tab bar.
- `TopLine.tsx`: status only: `Signal`, the away state while not Here, the PC link with its shape (Refresh only while stale or unreachable), then Claude's state.
- `TabBar.tsx`: the 56px tabs, each a shape, a word and its status words; the open one is filled, bold, barred and `aria-current`. Rooms is the fifth, shown once the rooms list has been read.
- `keepEnd.ts`: keeps Chat and Voice at their end when the keyboard resizes the page.
- `shell.module.css`: the four-row layout and the tabs.

**Public API** (`index.ts`): `MobileApp`.

A question shows as a sheet over the bottom of the tab and its message box, above the tab bar, on every tab. As a strip (hidden, or a room's before Show) it takes its own row under the tab and above the message box or result strip, so those and the approval cards don't move while the log has room to give (`questions`' `QuestionCell`; `.shell` has three rows).

**Depends on:** `questions`, `result` (`ResultStrip`), `state`, `status`, `time`, `ui`, and the other `mobile/*` packages.
