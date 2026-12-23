# rooms/shared

What more than one Rooms pane uses (create, join, opt-in, settings). Import from `index.ts`.

- `NotBuilt`: what a pane shows until its unit lands; imported from its own file.
- `ModeChoices`: the four modes as radios.
- `inputClass`: the themed text field, the same box the email line uses.
- `EmailConsent`, `emailDraftFrom`, `emailBlock`: the email kept on this PC and the consent to keep it. Editing the address unticks the box.
- `useRoomsSettings`: the rooms-wide settings, with `retry`.

Depends on `../../../../rooms`, `../../../../api/rooms`, `../../../../state` and `../../../../ui`.
