# mobile/voice

The phone page's Voice tab: `VoiceView` (`Running - <phase>` or `Stopped`, who started it (`status`'s `startedByWords`), one button that runs right away and whose label follows Voice's state (`voiceButton` in `state`): `Start voice` while stopped, `Stop voice` while running or `starting`, then the feed of `FeedRow`s (`heard` quoted, `said` plain, `note` faint), newest at the bottom; an empty feed shows the shared `empty` state, `NOTHING HEARD YET`), with the app-only `Phone mic and glasses` row above it. The button's outcome shows on the shell's result strip.

- `VoiceTab.tsx`: the tab. `VoiceView.tsx` and `FeedRow.tsx` (with `feed.module.css`) are the view and its feed rows.
- `BridgeLink.tsx`: inside the glasses app only, a plain link to `signal-app://bridge`, which the app's WebView catches to open its native bridge screen (no JavaScript bridge).
- `appAgent.ts`: `isInApp` reads the app's mark (`SignalGlassesApp/`) off the user agent; phase 3's app sets it. `SIGN_IN_URL` (`signal-app://signin`) is the other link the app catches: `mobile/signin`'s in-app signed-out page goes to it to have the app sign it in again.

**Public API** (`index.ts`): `VoiceTab`, `BridgeLink`, `isInApp`, `APP_AGENT_MARK`, `BRIDGE_URL`, `SIGN_IN_URL`.

**Depends on:** `empty`, `scroll`, `state`, `status`, `time`, `ui`.
