# empty

`EmptyState` is the one empty state (Home's log, the phone's Voice and Tasks tabs, tool pages): `ui`'s dashed-ring `Mark` one text row tall in `--fg-2`, a `.hud-label` naming what is missing (`label`, sentence case; the HUD style capitalises it) and its children under the label in `--fg-2` (one line, or a few for Chat). The label carries the meaning, the ring only repeats it.

| View   | Label                 | Line                                                                  |
| ------ | --------------------- | --------------------------------------------------------------------- |
| Chat   | `NO MESSAGES YET`     | how to send (the agent you picked answers); then where the rest is    |
| Voice  | `NOTHING HEARD YET`   | `When Voice hears or says something, it shows here.`                  |
| Boards | `NO SAVED BOARDS`     | `Ask Claude to save a board and it's listed here.`                    |
| Tasks  | `NOTHING IN PROGRESS` | `No tasks right now. Claude lists its work here when it starts some.` |

Public API: `index.ts`. Depends on React and `ui` (`Mark`).
