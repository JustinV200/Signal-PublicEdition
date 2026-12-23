# rooms

What the desktop Rooms page (`toolpages/comms/rooms`) and the phone's Rooms tab share: the words, one store of room reads, the list, names, and how a write and a part are shown. Import from `index.ts`.

- `words/`: mode, grant and power words; `plainName`, `nameOf`, `listNames`; list, tab, standing and time words; `writeBlock`.
- `live/`: `useRoomHead`, `useRoomPart`, `useRoomWorking` and `refreshRoom` on one store (one read per room at a time; live values that arrive during a read win over its reply); `useRoomsListing`; `useRoomWatch` and `useTypingSender` (`send/`); `createHeldStore` (in memory only).
- `people/`: `PersonName`, `RoomName`, `PersonKey`, `PersonLabel`. Where no member list shows a person's key, `KeyedName` (or `keyedName` in a string) puts it before the name.
- `act/`: `useRoomAction`, `ActionLine`, `outcomeOf`; `settle` (one send's result, with a time limit) and `tooLongWords` (the message size limit), for the desktop's and the phone's boxes.
- `parts/`: `PartGate` (loading, error and stale states of a part).
- `look/`: the shared CSS looks (`look`) and `WarnText`.
- `list/`: `RoomList`.
- `said/`: how members' and agents' words are drawn (`SaidRun`, `NoteLine`, `SaidName`, `shownAt`, `saidWhen`).
- `chat/`: `ChatThread`. `agent/`: `AgentThread`, `WarningLine`.
- `thread/`: the thread engine and log those two share; only `refreshThread` is public.

Imports only `api`, `api/rooms`, `state`, `ui`, `status`, `time`, `empty`, `markdown`, `scroll` and `messages`. Never `shell` or `toolpages`: the phone uses it too.

## Rules for every rooms screen

1. Names are untrusted. Show one only through `PersonName` or `RoomName`; in a string (a confirm question, an `aria-label`) use `plainName`. Never markdown, a link or `dangerouslySetInnerHTML`.
2. Greyed, never hidden: `Button`'s `offReason`, and the same words as text beside it. One shared reason is shown once per group of buttons.
3. A control whose route answers `not_built` is greyed with `Not available yet`.
4. A state is a mark plus a word: `StateTag`, or `WarnText` for `!`.
5. Every write goes through `useRoomAction` and shows its result with `ActionLine`. The one exception is the recovery code's Done, which closes its panel however it goes: the card comes back while a code waits.
6. Panels unmount on a tab or page switch. What must survive lives in a `createHeldStore`, never in component state or localStorage. A room's message draft lives in the composer's store (`boxFor(draftKey)`), so no rooms screen keeps one. The one exception is the phone's Rooms tab (`src/mobile/rooms`), which keeps each room's draft in localStorage because Android can drop the page at any time.
7. CSS uses tokens only; shared looks come from `look`.
8. Under 860px use `@media (max-width: 859.98px)`, as the frame does.
