# throttled

Throttled mode's switch: only a few agents work at once, and the others wait their turn (`tools/sessions`, `daemon/throttled_mode`). Home shows it under the agent list and the phone on its Home.

- `ThrottledControl.tsx`: the switch, `Agents at once` (1 to 100), what it does in a line, and while it is on `Throttled: 2 at once, 3 waiting`. It shows the store's `throttled_mode` event, so a change from the CLI, the phone or a desktop shell shows too. A daemon too old to know the mode shows nothing; one that stopped answering turns the controls off and says so.
- `saver.ts` (`ThrottledSaver`): the saves (`POST /api/throttled-mode`), one at a time. After a failure the switch shows the real state again, and a chosen number stays, with Try again.
- `words.ts`: the bounds and sentences.

Public API: `index.ts` (`ThrottledControl`). Depends on `api`, `state` and `ui`.
