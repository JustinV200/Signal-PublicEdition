# settings/share

`WHAT YOU SHARE`. Public API: `ShareSection`.

| Control                                       | Sends                                                 | Asks                               |
| --------------------------------------------- | ----------------------------------------------------- | ---------------------------------- |
| A join report row's `Save`                    | `{room}/report {part, on, <its content when edited>}` | nothing (the click is the consent) |
| `Share nothing`                               | `{room}/report {nothing: true}`                       | nothing                            |
| Sharing `On`                                  | `{room}/share-setting {sharing: "on"}`                | desktop                            |
| `Ask me each time` from `Off`                 | `{sharing: "ask"}`                                    | in place                           |
| `On` to `Ask`, `Off`, `Turn file sharing off` | one call                                              | nothing                            |

`reportWords.ts` is pure: the typed file list and what one row sends. Unsaved ticks and texts are held by room and part; typed file paths never leave the row's own state.

Depends on `rooms`, `api/rooms`, `ui`, `shared` and `settings/form`.
