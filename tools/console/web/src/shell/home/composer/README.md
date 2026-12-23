# composer

The composer of Home, and of any pane that passes its own seams (ds1 4.3, ds2 4): the Skills button, the message box, Stop & send and Send, plus the lists that fill the box. Skills opens a listbox of skills above the box; a `/` at the start of an empty box opens the same sheet with `SKILLS` then `COMMANDS · <agent>`, filtered and ranked as you type; `/model` then lists the console's model aliases. Picking puts `/<name> ` in the box. On Home a draft that reads `/name args` is sent through `POST /api/agent/command`, never raw to main. A private job's box has no Skills button and its `/` menu lists session commands only, since skills and prompt commands go through Main.

Public API: `index.tsx` exports `Composer`, `commandGroup` (a list group from command rows), `useCommandList` (one agent's commands and skills), `boxFor`, `sentPatch` and `draftMessage` (a box's kept draft, also used by a tool page's chat strip, and what Send makes of it) and the types `ComposerTarget`, `CommandSource`, `CommandChoice`, `ComposerMessage`, `SendOutcome`, `MenuGroup` and `MenuItem`. It depends on `api` (`getCommands`, `runCommand`), `input`, `skills`, `state` and `ui`, and must never import `toolpages` or anything else in `shell`.

`Composer` takes two optional props (`seam.ts`): `target` (where Send goes, its words, whether it is working, `offReason`, `draftKey`, and optionally `typed` on each edit and `stopped` on blur) and `commands` (what the lists show). With neither it is Home's. A tool page imports it from `home/composer/index.tsx` only; `rooms/` and `mobile/` may not. A caller must:

- pass both props, set `target.draftKey` to one key per room and tab, and use that key as `Composer`'s React `key`;
- filter groups with no rows (and no `note`) out of what `commandGroup` returns;
- make the parent's first element child the pane's head, because `usePopRows` measures from it;
- give every skill row a distinct `path`;
- settle every promise `target.send` returns, because the box stays locked until then, even across room switches: give each request a timeout, and resolve a question that closes or unmounts unanswered as `{ kind: "kept", words: null }`.

A draft, with its picked skill and failure line, is kept in memory by `draftKey` (never browser storage), so switching rooms or pages keeps it; a reload doesn't. Home's is kept the same way under its own key, one box whichever ordinary agent is shown; each private job has a box of its own, so its unsent text can't be sent to anyone else. A send's result lands in its box whether or not it is on screen, and clears it only while it still holds what was sent (`sentPatch`). While a room's send is out its box is read-only and its lists and send buttons do nothing; Home's is never locked. In a room any edit or pick clears a failure, so Retry always sends what the box shows. The `Which skill?` question, the open list and the Up / Down position are the component's and are gone after leaving.

With its own `target` the box has no `console-input` id and Up / Down don't recall (the history is Home's).

## Files

- Root: `Composer.tsx` (the props, Home's by default), `ComposerBox.tsx` (layout, Send), `seam.ts` (the two seams' types), `ComposerNotice.tsx` (the line or the refusal alert above the box), `composerKeys.ts` (the key table), `composer.module.css`, `useIsNarrow.ts`.
- `menu/`: `Popover.tsx` (the sheet, its listbox, groups and state lines), `MenuRow.tsx`, `SummaryToggle.tsx` (a Skills row's chevron), `useComposerMenu.ts` (what is open, its groups, the pick), `listKeys.ts` (acts on keys), `useMenu.ts` (open state, the `/` open and close rules, outside click), `usePopRows.ts` (row cap from the room above the box).
- `items/`: pure list logic: `menuItems.ts` (groups, selection moves), `rank.ts`, `agentGreys.ts`, `popRows.ts`, `summaryKeys.ts` (which Skills rows are open), `sourceWords.ts` (the binding line; the source tag and its words come from `skills/`).
- `draft/`: `boxStore.ts` (what a box holds, kept outside the component), `rules.ts` (when it is locked, kept or cleared).
- `send/`: `slashDraft.ts` (parse the draft, the message to send, the pick's binding, the POST body), `useSend.ts` (one send from a box through the target), `WhichSkill.tsx` and `SendFailure.tsx`, `useCommandList.ts` (GET, cached per agent), `localNote.ts`.
- `home/`: Home's seams: `useHomeTarget.ts` (chat send, command POST, Notes, refusals) and `useHomeCommands.ts`.

## Decisions

- Both lists are `listbox`es (ds2 4.1 overrides ds1's `menu`). The popover floats over the log (`z-index: 6`, over the question dialog's 5); the composer must not become a stacking context.
- A Skills row with a summary has a chevron toggle (collapsed by default, not a tab stop). Right / Left on the selected row open and close it, so keyboard users never need the button. It nests inside the option (the one exception to "nothing interactive inside") because the listbox owns focus through `aria-activedescendant`; the option's `aria-describedby` points at the sentence while it is open. A summary taken from the description says "(from its description)". The `/` menu has no toggle.
- A skill pick binds the skill's folder as `source` for Send while the name in the box is unchanged; the binding line says which one runs when the name is in more than one place.
- `/stop` and `/clear` are greyed from the shown agent's live state on this page (the daemon's list is static); the server still decides on Send.
- `/model`'s list is the console's own aliases (`state.server.models`); `current` marks the one the shown agent runs.
- Every draft shaped `/name args` goes through the command route, listed or not; the server refuses unknown or ambiguous names in words. Readouts show as a local Note on the shown agent's log; a refusal shows as an alert and the draft stays.
- Enter during IME composition neither sends nor picks.
- `All skills…` opens Settings, then scrolls to the element with id `settings-skills` if it exists. Settings' Skills section carries that id (`SKILLS_SECTION_ID`, from `skills/`).
