# result

The result strip, used by the phone page's Voice tab: one fixed row for the newest action the page sent (`state`'s `lastActionRow`): `<action> · done: <result>` for 30 s, or `<action> · failed: <error>` with `Retry` (the same action; one the confirm rule flags, such as a load over a drawing, asks Yes / No first and runs only on Yes) and `Dismiss`, until dismissed or the next action. Always there, empty when idle, one line high (two below 720px, where the words wrap), so a result never moves what is around it. Only its words are the `role="status"` live region, so Retry and Dismiss are never read out with each change; a done result clears on one timeout, not a ticker. The caller keeps the dismissed row's id (so a dismissal outlasts a view switch) and may pass `afterClick`, run after Retry or Dismiss.

- `ResultStrip.tsx`: the strip.
- `retryGate.ts`: `startRetry` (runs at once, or returns the question the confirm rule asks) and `answerRetry` (runs on yes only).
- `result.module.css`: its fixed row.

Public API: `index.ts` (`ResultStrip`). Depends on `state` and `ui`.
