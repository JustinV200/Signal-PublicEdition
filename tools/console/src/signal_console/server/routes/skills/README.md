# server/routes/skills

Every route here is door: local (the phone door never has them).

- `list.py`: `GET /api/skills`, the installed skills from `signal_console.skills.catalog`. Each row also gets `installedWith`: the display name of the tool whose setup `skills` entry installed it into `~/.claude/skills/`, else "".
- `import.py`: `POST /api/skills/import {kind: "folder"|"git", source, name?, replace?}`, `GET /api/skills/pending`, `POST /api/skills/discard {name}`.
- `approve.py`: `POST /api/skills/review {name}` (hashes the waiting import and returns it in full), `POST /api/skills/approve {name, digest}` (shows the desktop Allow/Deny dialog; only Allow installs).
- `make.py`: `POST /api/skills/make {idea}` (Make one with Claude, `skills/make`): 409 in words when `skill-creator` isn't installed or a make is already running, else 202 and the outcome arrives as a feed note. `POST /api/skills/make/stop {agent}` removes that run's scratch manager (409 for any other id).
- `propose.py`: `POST /api/local/skills/propose {folder, name?, replace?}` (local key only, never on the phone door): the folder import for `console skills propose`, plus a feed note.
- `common.py`: the import context, the import choices (`import_choices`), the 409 refusal reply and the `@refusing` guard they share (no routes).

A refusal, or a disk error (only its plain reason is sent), is a 409 `{error}` in words, plus `clash: {name, canReplace}` for a taken name or `review` when the files changed since the review. See `skills/imports/README.md`.
