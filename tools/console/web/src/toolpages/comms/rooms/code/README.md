# rooms/code

The Code tab (Full trust and Secure rooms). `index.tsx` is the tab: warnings, a line for the files waiting on the Files tab, linked repos, work in progress and a count of what agents shared.

- `RepoRow`: one repo and its buttons. `Stop sharing` and `Unlink` never open the desktop dialog and are greyed only while another answer is out.
- `RulesForm`: branches, folders and patterns. Saving opens the desktop dialog. The edit is held outside the panel.
- `LinkRepo`: the folder path (held per room) and what linking shares. Linking opens the desktop dialog.
- `Work`: work in progress; none in Secure rooms.

Waiting shares are answered in `../shares`; whether agents may share is in `../settings/share`.
