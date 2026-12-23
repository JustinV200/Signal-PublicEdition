# mobile/words

The phone page's status in words, pure so it is easy to test: the words under each tab (`2 new`, `2 need you`, `running` / `stopped`, Rooms' `2 new` / `1 to vote`, or `?` when the list couldn't be checked), the PC link line (`Connected to the PC`, `Connecting to the PC…`, `No update for 25s`, `Can't reach the PC · trying again in 8 s`) and Claude's line (`Claude · working 0:42`, `No Claude session`, `Claude session closed`, with `(last known)` while stale). Each line comes with a `ui/Mark` shape; colour is never the only cue.

**Public API** (`index.ts`): `tabCounts`, `tabWords`, `pcWords`, `claudeWords`, types `TabCounts`, `LiveWords`, `PcWords`.

**Depends on:** `api` (stream staleness), `state`, `status` (turn and count words, the `(last known)` suffix), `time`, `ui` (shape names), `mobile/nav` (the tab type).
