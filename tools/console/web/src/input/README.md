# input

The input helpers the composer, ChatBox, questions, models and Settings share.

- `ConfirmLine`: a question in 600 with `Yes` and `No` buttons (hints `y` and `n`), shown in place while an action asks first (`settingskit`'s `InlineConfirm` takes the y, n and Esc keys for it).
- `useHistoryRecall` recalls history on Up/Down over the last 50 sends in `history.ts`, kept in localStorage so they survive closing the window; storage that is blocked or throws leaves recall to the current page load.
- `useAutoGrow` grows a textarea from 1 to 8 rows.
- `focusInput()` and `INPUT_ID` let other packages return focus to the message box.

Public API: `index.ts`. Depends on `ui`.
