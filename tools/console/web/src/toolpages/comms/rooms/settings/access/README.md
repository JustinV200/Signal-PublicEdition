# settings/access

What the room's asks may do on this PC. Public API: `ToolAccess` (tool picks and room full auto) and `RunsAsks` (`I run asks for this room`).

| Control                                            | Sends `{room}/access`                    | Asks                                   |
| -------------------------------------------------- | ---------------------------------------- | -------------------------------------- |
| `Save tools`                                       | `{removePicks}` first, then `{addPicks}` | desktop, when an added set isn't quiet |
| `Room full auto` on                                | `{fullAuto: true}`                       | in place, then desktop                 |
| `Run asks here…` / the switch on                   | `{contribute: true}`                     | desktop                                |
| Turning off, `Use no tools here`, `Don't run them` | one call                                 | nothing                                |

`picks.ts` is pure: the rows, which sets are quiet, and what a removal's reply says is still on. Unsaved ticks are held in memory by room id.

Depends on `rooms`, `api/rooms`, `ui` and `settings/form`.
