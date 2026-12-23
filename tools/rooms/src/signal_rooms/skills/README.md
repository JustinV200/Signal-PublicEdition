# skills

A room at Full trust has skills in `skills/<name>/`, synced like any other file. Each member
approves each skill before it can run on their machine. Importing doesn't approve, and approvals
are never synced or signed.

Public API: `room_skills_for(context)` -> `RoomSkills` (`rows`, `review`, `preview`, `approve`,
`unapprove`, `set_auto_approve`), `import_skill`, `prepare_run(skills, room, name)` -> `SkillRun`,
`skill_block(run, arguments)`, `SkillRefused` (`code` and words).
`rows` refuses a member's room that isn't open yet (`not_ready`) rather than call it below Full trust.
The same refusal can show for about 5 s after a kick, until the rooms index catches up, and says
the folder is missing when that is why the room isn't open (put it back and restart Signal Rooms).
`rows` waits at most 0.5 s for the room's file lock. Without it, `description` is `""`.

## The digest

A skill is every live manifest entry under `skills/<name>/` (names `[a-z0-9][a-z0-9-]{0,63}`;
300 files and 5 MB at most; `SKILL.md` at the top). The digest is sha256 over
`path\0sha256\n` for each file in path order: the console's `Snapshot.digest`. It comes from the
manifest, so a change counts the moment its version arrives, before its bytes do.

No file or folder in a skill may start with `.` (`dot_name`): Claude Code loads a copied-out skill
holding `.claude-plugin/plugin.json` as a plugin and runs its hooks.
Accepted limit: an invisible character before the dot that `check_rel_path` lets through (such as
U+FE0F) makes it an ordinary name; this matters only on Linux folders set to ignore case.

## When a skill runs

Approvals (pins and auto-approve) are saved under the room's agreement (`choices/`, the mode
group) and count only while it holds: after a leave and rejoin, a kick (only a placed one counts)
or a lowered room mode, nothing is approved until ticked again. Any stored leave of ours ends it,
even one the log later drops in a re-order. Turning auto-approve off and unapproving also work
after leaving.

`prepare_run` needs us at Full trust in a live room and a skill without problems. Then:

1. The digest equals our pin: the frozen copy is loaded, re-hashed and run.
2. Auto-approve is on: the current synced version, read and verified, is run. Nothing is pinned.
3. Otherwise it is refused (`changed` or `not_approved`).

The run gets the text itself inside the prompt (`untrusted_room_skill_content`), because the
room agent can't read `.state`. Binary files and files past 48,000 characters are listed as left
out (a count stands in for any the list has no room for). Bundled scripts arrive as text, not as
files it can run.

## The frozen copy

`<state>/rooms/<id>/skills/<name>/<first 16 of the digest>.json`, owner-only: the file paths and
bytes. The short name keeps it under Windows' path limit; loading checks the whole digest.

## For the console (U40)

- **Import into a room:** the existing folder or git import and full review run as now. The last
  step calls `/skills/import` with the quarantine's `skill` folder and the reviewed digest.
- **Approve and auto-approve on:** `/skills/preview` -> `signal_confirm` with `title` and `lines`
  (member text through `sanitize_text`) -> on Allow, `/skills/approve` with the same digest. A
  `changed` refusal opens the review again. Turning auto-approve off and unapproving need no dialog.
- These routes never go on the phone door.

## Known gaps and limits

- An unapproved skill's files are in the room folder, so the room agent can read them like any
  `notes.md`: data, under the same tool limits. Nothing here puts its text, name or description
  into a prompt. Later units must pass agents only names, or framed descriptions, of unapproved
  skills.
- Two changes to one skill file at once leave a conflict copy inside the skill; it doesn't run
  until the copy is deleted.
- A skill update that turns a folder into a file never arrives on other members' PCs: the
  emptied folder is left there and is in the way. File transfer has to fix this.
- A process running as the owner's Windows user can edit both the pin and the frozen copy.
  Managed sessions can't read or edit `.state`; hand-started sessions have no deny rule for
  `tools/rooms/.state`.

Depends on `files`, `files.transfer`, `store`, `choices`, `identity`, `checks`, `owner_only`, `paths`,
`daemon.context` and `packages/untrusted`.
