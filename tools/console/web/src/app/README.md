# app

The top of the tree. `App` mounts the store and gates on the session: `signin`'s `SignIn` on 401, nothing while checking or while the UI choices (`uiprefs`' `useLoadUiPrefs`, `GET /api/ui/prefs`) are read (so the header's usage windows paint right the first time), then `shell`'s `Shell` (plan D2), the only desktop shell: the header, the band under it (the server-down notice, which `App` passes in because shell can't import app, then Help and the tour bar) and the page the view picks. Beside it, `useShellReads.ts` runs the reads the shell shows: `useConsoleHealth`, `useUpdates` and the window title with the counts (`status`'s `windowTitle`: `(2 new, 1 needs you) Signal console`, back to `Signal console` when it unmounts on sign-out).

- `OfflineNotice.tsx`: once the server has not answered for 10 s (`OFFLINE_NOTICE_MS`), a block says so (`App` passes it into the shell, which shows it first in the band above Home or the page) in words, that the page reconnects by itself, and gives the cached command with Copy.
- `useConsoleHealth.ts`: reads the console's own checks (`GET /api/health`) into the store's `health`: once at sign-in (the `state unknown` cause needs them), each time Settings opens (leaving doesn't count), on Refresh and on Settings' `Check again` (`healthTick`); never on a timer. A failed read keeps the last rows with its reason; a 401 signs the page out.
- `useUpdates.ts`: reads the update status into the store (on load, every 5 minutes, and after each check, update or undo).
- `app.module.css`: the server-down notice.

Public API: `index.ts` (`App`). Depends on `api`, `context` (it gives Copy context Signal's folder), `state`, `status`, `signin`, `ui` (`OpenCommand`), `time` (the notice's ticker), `shell`, `look`, `views/setup` and `uiprefs`.
