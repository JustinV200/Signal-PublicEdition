# toolpages/hardware

The hardware group's pages in the new shell (plan m2-u09), and Fleet. Each is a `page.tsx` found by `toolpages/index.ts`'s glob.

- `audiohub/`: **Audio hub**, the old Voice tab. State row and one Start/Stop voice button, the voice feed (SSE, `↓ N new`), and the Devices block: two device picks that save `audio.input_device` / `audio.output_device` through setup. The page claims those two ids (`ownsSettings`), so the frame leaves them out of its forms.
- `whiteboard/`: **Whiteboard**, the old Boards tab. Head line with Realign and Full calibrate, a facts line, the list of boards and the preview of the picked one, and Advanced facts with `Stop whiteboard`. Its settings are grouped by `settings/settingsLayout.ts` (five sections, with the `Line up the board` step list in Camera and fit). On the phone a row is at least 48px tall.
- `sleepmode/`: **Sleep mode**. The big state and its until / since line, `Sleep now` (asks in place, then posts `sleep.on` with the typed `wakeAt`) or `Wake` (never asks), the SCREENS and RGB LIGHTS lists with the last step's notes as `!` lines, and Advanced facts (wake task, keeper, projector match, paths). `poll` page: the frame reads `sleepmode status --json` plus the lighting files every 10 s; the tab reads `on until 07:00` only while asleep. The page claims no settings (`lighting.enabled` is a switch in the frame's side form).
- `fleet/`: **Fleet**, "Your devices". A read-only list: "3 of 5 online", a PCs block and a Phones block (name, `This PC`, the system in words, `online` or `offline` with `last seen 18 Dec`, as a Mark plus a word), then "Paired with this console" (label, paired and last-used days, or how to pair or turn phone access on). Tailscale's phones and the console's paired ones can't be matched, and the page says so. `poll` page; the tab reads `3 online`. `parse.ts` (boundary), `fleetWords.ts` (pure words), `DeviceRows.tsx`, `PairedPhones.tsx`, `FleetView.tsx`. No settings, no Advanced facts, no buttons.
- `shared/`: the pieces the pages use (`FactRows` is the label / value / detail list the Sleep mode lists use, `PathRow` a path with Copy): `outcomeFor` / `useActionOutcome` / `ActionOutcome` (what a button just did, beside the button, with Retry and Dismiss). The confirms (Send to projector over a drawing, Full calibrate, Sleep now) are `ui`'s `ConfirmInPlace` with `keys="window"`: the question where the button was; `y`, `n` and Escape answer it outside text fields, and focus goes back to the button after No.

## Data

- `events` pages: the state row, the feed and the board list read the shell's store (`voice`, `voiceFeed`, `board`), so nothing polls and nothing runs a CLI to read.
- Sleep mode is a `poll` page: the frame re-reads `sleepmode status --json` plus the lighting files every 10 s (no SSE slice), and the tab words come from the same read.
- The voice setting is a Select of every voice in the voice file (the frame's `SettingChoice`, from `GET /api/tools/audiohub/choices?source=voices`) with a `voice/VoicePreview.tsx` button under it (`settingExtras` in `page.tsx`) that posts `/api/tools/audiohub/preview` and shows the hub's words with a check or cross mark. The device picks use the same `ui` Select.
- The device list is the one read of its own: `GET /api/tools/audiohub/devices`, on open and on Refresh devices only (never on the frame's 10 s or 30 s polls), because `audiohub devices` is a slow process.

No button reaches hardware from the browser: every one posts `/api/action` (`voice.*`, `board.*`, `sleep.*`) and the server runs the tool's CLI. Page text from a tool (device names, save names and descriptions, hub lines, the sleep tool's monitor labels, lighting lines and notes) renders as text, never markup.

Depends on `toolpages/frame` (entry point: types and `ListStateBlock`), `state`, `api`, `ui`, `scroll` and `time`.
