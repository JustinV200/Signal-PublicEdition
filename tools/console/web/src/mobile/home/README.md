# mobile/home

The phone page's Home tab, ordered for an owner who is away: first the YOU block (the desktop's `AwayControl`: Here, Away until, I'm away / I'm back), then NEEDS YOU (each waiting task with what it needs and Reply), then one row each for Claude, Chat, Tasks and Voice that opens its tab, Throttled mode's switch (`throttled`'s `ThrottledControl`, the same as under the desktop's agent list), the devices collapsed (`5 on · 1 off`, rows in words when opened, no controls), the look collapsed (the desktop's theme switcher and High contrast switch), then Settings' Full auto section (`settingskit`'s `FullAutoSection`: the same switch, and the same warning before it turns on).

- `HomeTab.tsx`: the column (it renders `FullAutoSection` itself).
- `NeedsYouList.tsx`: the `needs_you` tasks with `nav`'s `ReplyButton`.
- `SummaryRows.tsx`: the four rows that open a tab.
- `DevicesBlock.tsx`: the `<details>` block fed by `views/devices`' `useDevices` poll.
- `LookBlock.tsx`: the `<details>` block holding `look`'s `LookSwitcher`.
- `home.module.css`: the layout.

Needs you lists waiting questions first (a `?` row with the time left and Show, which opens the sheet), then tasks.

**Public API** (`index.ts`): `HomeTab`.

**Depends on:** `questions`, `api` (types), `look` (`LookSwitcher`), `state`, `status`, `time`, `ui`, `views/devices` (`AwayControl`, `useDevices`, `DevicesMeta`), `settingskit` (`FullAutoSection`), `throttled` (`ThrottledControl`), `mobile/tasks` (`headerCounts`), `mobile/nav`, `mobile/words`.
