# triggers/world/kinds

One module per outside trigger kind. Each exports `KIND` (a `TriggerKind` with validate, describe, `checked` every N minutes and `poll` through `hook.as_kind_poll`) and `poll(spec, memory, sources)`, the poller tests call directly.

| kind | module | checks |
|---|---|---|
| `mail` | `mail.py` | `mail search` JSON, new message ids |
| `text` | `texts.py` | `rcs search`, or `rcs conversations` + `rcs read` for a contact; never the owner's own texts |
| `room_message` | `room_message.py` | `rooms events` past its cursor: other members' chat messages and mentions, never agent threads or direct messages ("any room" means rooms only); once we're out of the chosen room or it has ended, every check with nothing left to fire fails with "You're not in that room any more, or it has ended, so this schedule can't run." (written to the scheduler's log only) |
| `calendar` | `calendar_soon.py` | `calendar agenda --json`, timed events within N minutes |
| `github` | `github.py` | `gh pr view` or `gh run list`, a state change |
| `file` | `files.py` | size and modified time of a path under home or the repo |
| `web` | `web_page.py` | the guarded fetcher, a hash of the page text |
| `threshold` | `threshold.py` | an approved allowed command's JSON, a field crossing a line |

- **API:** `KINDS`, `POLLERS`.
- **Depends on:** `triggers.world` (common, event, sources, hook, web), `checks`, `commands`, `paths`.
