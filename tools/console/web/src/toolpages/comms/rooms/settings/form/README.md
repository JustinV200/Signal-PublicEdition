# settings/form

The rules the settings screens share. Import from `index.ts`.

1. **A write sends the change**, never a list as last read (`changeSet.ts`). After every write, whatever the answer, call `refreshRoom(room.id)`: the screen shows what the next read says.
2. **A value that couldn't be read is never drawn as off or on** (`known.ts`, `NotKnown`). A failed read makes it `failed`, older data or not.
3. **Taking back never waits for a read** (`mayBeOn`, `TakeBack`). `TakeBack` stays mounted; `isOffered` shows its button.

Also: `useDraft` (an unsaved edit, kept in memory over a tab switch, keyed `<room>:<section>`), `SaveRow`, `AskFirst` (a question before something is given: Cancel focused, yes waits 1.5 s) and `READY` (what the console still holds).

A control that gives more is greyed with the first of: `ownerBlockedWhy` (owner-only, `End room` excepted), `blockedWhy` (`Leave` excepted), the `you.canAct` reason, `Not available yet`, the draft's own reason. Say the reason on screen too.

Depends on `rooms`, `api/rooms`, `ui` and `join/summary` (`ARM_MS`).
