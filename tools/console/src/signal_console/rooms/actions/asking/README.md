# rooms/actions/asking

The room actions that can raise a desktop dialog. Public API: `ASKING`, a tuple of `Action`, and `SharedFile`, a waiting file's bytes for its download.

| File | Actions |
|---|---|
| `admin.py` | kick, promote, demote, end, mode (always ask) |
| `roles.py` | reinstate, powers, grants (ask only when the preview says so) |
| `setting.py` | setting: name, model, payer (the same) |
| `leaving.py` | leave: asks only when the copy is deleted; an owner's is held |
| `access.py` | access: turning on and risky tool picks ask; turning off never does |
| `skills.py` | skill-approve, skill-auto |
| `files.py` | deletes-send |
| `given/` | opt-in (always asks), share-setting (asks only for `on`) |
| `code_sharing/` | repo-link and repo-rules (ask; stop sharing never does); share-review, share-answer (a yes asks, and needs the file shown whole or saved whole first), share-refuse-all |
| `now.py`, `preview.py`, `run.py` | what the dialogs share |

## Adding a dialog

- `question()` reads everything from the daemon with new reads and returns `(body, Question)`;
  the gate calls it twice and sends only if both match.
- Every field of the body shows. Our lines and keys go in `fixed`, other people's text goes
  through `said` into `theirs`.
- A turn-off goes through `take_back`, never through the gate.
- Add its row to `tests/server/routes/rooms/writes/test_asking.py`.

Depends on `rooms`, `rooms/power`, `rooms/reads`, `rooms/shapes`, `rooms/errors` and the rest
of `rooms/actions`.
