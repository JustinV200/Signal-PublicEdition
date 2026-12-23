# mobile/signin

The phone page's signed-out state (the desktop's `signin` shows `console open` with Copy, which means nothing on a phone).

- `PhoneSignIn.tsx`: inside the glasses app (`voice`'s `isInApp`), `Signing in again…`, and after about 2.5 minutes `Still signed out: swipe the app away and open it again.` While it shows it asks the app to sign in again at once and every 65 s (just over the app's one-a-minute gate): it goes to `signal-app://signin` (`SIGN_IN_URL`, which the app's WebView catches) and calls `GET /api/state`, whose 401 the app also sees (`askAppToSignIn.ts`: a bare fetch with no token, so it never clears a token a sign-in has just stored). The app then loads a fresh `#k=` key, which `state`'s hashchange retry redeems. In a plain phone browser: the server's reason, then `On the PC, run console phone link, then open the new link on this phone.`
- `browserDevice.ts` (pure: pair, store the device token in localStorage, trade it for a login key; a 401 clears it) and `browserSignIn.ts` (its wiring: `#pair=` at startup, and the silent re-sign-in, which runs when the browser sign-in screen mounts (at most once per 60 s) and sets the fresh key as `#k=`). The browser branch also says how to pair when no token is stored.
- `signin.module.css`: its column.

**Public API** (`index.ts`): `PhoneSignIn`, `askAppToSignIn`, `isBrowserPaired`, `pairFromLink`, `signInWithDevice`.

**Depends on:** `api` (`NOT_SIGNED_IN`, `pairDevice`, `requestLoginKey`, `UnauthorizedError`), `signin` (`asSentence`), `status` (`APP_NAME`), `mobile/voice` (`isInApp`, `SIGN_IN_URL`).
