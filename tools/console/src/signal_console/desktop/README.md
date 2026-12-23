# desktop

The key for a desktop shell: a bar, panel, launcher or notification list that shows Signal outside the console's page. The console doesn't care which shell it is.

`DesktopKey(state_dir)` reads and writes `.state/desktop-key` (owner-only, one line). `console desktop enable` makes it, `console desktop disable` deletes it, and without the file the desktop routes refuse everything. It opens only `/api/desktop/*` (see `server/routes/desktop`), never a page session, so a leaked key can't reach settings, rooms, full auto or setup.

**Same-user limit.** Like the local key, the file is protected from other users, not from a program running as the owner. `.claude/settings.json` denies agents' file tools the file; an agent's shell isn't covered by that.

Public API: `DesktopKey`. Depends on `state_files` and `paths`.
