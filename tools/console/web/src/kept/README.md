# kept

Half-typed answers and picks for requests that wait on the owner, so leaving a page loses nothing. In memory only: a reload drops them.

Public API (`index.ts`): `useKept(key, about, start)` (a `useState` that outlives the component), `keep`, `keptValue` and `keepOnly(prefix, openIds)` (drops what was answered or is gone).

`key` names the request; `about` is what it said. A changed request reads as never typed in.

Keys: `answer:<ref>` (Needs you, `needsyou/`), `answer:jh-<id>` (job questions), `picks:<id>` (the question dialog). Message drafts live in the composer's box store, not here.

Depends on React only.
