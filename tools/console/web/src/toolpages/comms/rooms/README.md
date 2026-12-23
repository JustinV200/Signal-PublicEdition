# rooms page

The desktop Rooms tool page. `page.tsx` is the `ToolPage`; the shared words, reads, list and looks come from `src/rooms`, whose rules for every rooms screen hold here.

- `RoomsView.tsx`: list and place, side by side or one at a time under 860px; `Panes.tsx` is the one tree at both widths. `usePaneFocus.ts` moves focus and scroll (the rules are in `paneFocus.ts`); `useFocusRescue.ts` puts focus back when what had it is removed. A pane marks its heading `h3[tabindex]` or `data-place-heading` to receive focus.
- `places.tsx`: place kind to pane, the only registry of panes.
- `nav/`: what is open (its own README).
- `list/`: the shared `RoomList` with this page's buttons.
- `room/`: head line, standing, the needs-you stack (`stackCards.ts`), tabs (`tabs.ts`, `RoomTabs.tsx`) and the panel. `types.ts` is what a tab, a card and the composer are given. `body/` draws the room once its head is read, and finds its entry in the list.
- `shared/`: mode radios, email consent, rooms settings (its own README).
- `RoomsAdvanced.tsx`: the Advanced block.

Plug-ins, each its own folder with fixed export names and props. A unit replaces the body and adds files beside it, and needs no edit outside its folder: `chat/`, `agent/` (U42); `files/`, `settings/`, `settings/side/`, `optin/` (U43); `composer/`, `composer/question/` (U44b); `code/` and `shares/` (U45, each its own README); `notify/` (U46, its own README; the shell mounts its listener); `create/`, `join/`, `join/invites/`, `join/summary/`, `recovery/` (U41b1); `votes/`, `members/`, `dms/` (U41b2). Until then a pane reads `Not available yet`.

Depends on `..` (types), `../../frame`, `../shared`, `../../../api`, `../../../rooms`, `../../../state`, `../../../status` and `../../../ui`.
