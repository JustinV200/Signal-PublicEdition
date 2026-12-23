# rooms/nav

What is open on the Rooms page, kept at module level so another tab doesn't lose it. Import from `index.ts`.

- `useNav`, `currentPlace`, `openPlace`, `openRoom`, `openTab`, `closePlace`: the open place and each room's tab. Opening what is already open changes nothing.
- `closeRoomForGood`: closes a room that left this PC and opens nothing (place `none`). A pane closing its own room for good (gone, left, deleted) calls this, not `closePlace`.
- Only `placeFor` knows `none`; everything after it takes an `OpenPlace`. With nothing chosen, the last room shown opens, listed or not; the list's own pick is only for a page with none yet.
- `takeFocus(room, target)`: a focus asked for once, dropped when the open place changes. Targets: `members`: `make-code`, `pending`; `settings`: `leave`, `mode`, `handover:<member key>`, `skill:<name>` (opens that skill's review).
- `hideCard`, `showCard`: cards put away with `Not now`.
- `noteShown`, `shownRoom`: the room on screen (the notifier reads it). Shown counts as open, so it never changes by itself.
- `sendLastOpen`: tells the server the last room this window showed.
- `noteListScroll`, `listScroll`: where the stacked list was scrolled.
- `placeMark`, `useStillHere`, `isStillHere`: whether a late reply may still move the owner.
- `placeFor` (pure): which pane shows. `useIsStacked`: under 860px.

Depends on `../../../../api/rooms` (types), `../../../../rooms` and `../../../../ui`.
