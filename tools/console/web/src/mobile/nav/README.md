# mobile/nav

The phone page's navigation: the tabs (Home, Chat, Tasks, Voice, Rooms), which one shows, which room is open on Rooms, and Chat's message draft. Reply on a task that needs the owner opens Chat with `Re "<task name>": ` typed in and the box focused. Each tab switch and each opened room is a history entry (`place.ts`), so Back goes room, list, previous tab before it leaves the page. A bad room id in history opens the list.

**Public API** (`index.ts`): `NavProvider`, `useNav` (`tab`, `room`, `go`, `openRoom`, `draft`, `setDraft`, `reply`, `wantsFocus`, `focusTaken`), `ReplyButton`, `replyPrefill`, `TABS`, `TAB_LABELS`, `TAB_SHAPES`, `toMobileTab`, type `MobileTab`.

**Depends on:** `ui` (Button, the shape names).
