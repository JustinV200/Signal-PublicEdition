# toolpages/comms

The comms group's pages (plan m2, u07): Mail, Calendar, Texts, Mail digest and Brief. Each folder is a tool's setup id, with a `page.tsx` default export (`satisfies ToolPage<unknown, ListState, AdvancedData>`, `refresh: "poll"`).

- `mail/`: one row per account (a status word and mark, the alias and address, `N new`, `N sent`, the newest three messages (an `in` or `sent` cell, `to <name>` for sent) with `Show all N`, a sign-in fix with the command to copy), an Account and a Direction filter above the rows (each option with its count, a `Showing ...` line, remembered in this browser, also filtering Recent activity; `filter/`), and an Advanced block. Tab words: `N needs sign-in`, else `N new`.
- `calendar/`: the next 14 days grouped by day (`agendaWords.ts`: grouping, `now`/`ended`, tab words, summary), the cache under `Not updating` when Google fails or is slow, invites with Ask Main (the title quoted as outside text). Tab words: `N invite(s)`, else `next 18:30`, else `next Tue`.
- `rcs/` (the page is named Texts): the Phone block (`phoneLook`), conversations as `unread`/`read` flags (gmcli keeps a flag, not a count), the not-paired error block with how to pair (a check that couldn't run shows rcs's own words instead), and Advanced's engine version. Tab words: `not paired`, `can't check` or `not syncing`, else `N unread`.
- `mail-digest/`: the Last run block (a word and a mark; `Run now` asks in place through the ui's `ConfirmInPlace`, then posts `/api/tools/mail-digest/run`; off while a run is going), each account's window (current or behind), the files needing review and the announcements the hub couldn't speak. Tab words: `failed`, `running`, else `N to review`.
- `brief/`: the You line, the entries in the brief's sections with `Ask Main` per entry, and `Got it, all seen` (posts the newest seq shown to `/api/tools/brief/ack`; off with `nothing new to mark`). Tab words: `N waiting`, else `N new`.
- `rooms/`: the Rooms page (its own README).
- `shared/`: `StateTag` (re-exported from `ui`), `AskMain`, `FactList` (Advanced facts with Copy), `LogTail` (a log's last lines as plain text), `quoteOutside` (another person's text quoted and labelled for an Ask Main starter), the date helpers in `clock.ts`, `useNow` and the shared row styles; each page imports from its entry point.

Every provider field is parsed in the page's `parse.ts` (an odd field reads as empty; a row without its key field is dropped). Everything from a tool or a person renders as JSX text: no `dangerouslySetInnerHTML`, no `Markdown`, no link built from tool text. A state is a word plus a mark; colour only repeats it.

`TODO:` (r01) the frame's `updated Ns ago` is the page's fetch time, not the provider's `read_at` (which the Mail, Calendar and Texts summary lines show); let the frame prefer a view's `read_at`.

Depends on `..` (types), `../frame`, `../../api`, `../../ui`, `../../time` and `../../views/setup` (`HealthFix`).
