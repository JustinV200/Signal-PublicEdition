# webview

The console page's WebView, locked to the paired phone door.

Public API:
- `WebViewRules(address)`: `navigationFor(url)` -> LOAD_INSIDE (only `https://<paired host>:<port>`), OPEN_BRIDGE (exactly `signal-app://bridge`), SIGN_IN (exactly `signal-app://signin`, the signed-out page's ask; the client calls `onSessionLost`), OPEN_IN_BROWSER (any other http(s) link) or BLOCK (every other scheme); `blocksRequest(url)` for sub-resources outside the origin; `isSessionLost(url, status)` for a 401 from the door's `/api/`. Pure, unit tested as one table (a security boundary).
- `ConsoleWebClient(listener)` and `ConsolePageListener` (`onOpenBridge`, `onPageFailed(reply)`, `onSessionLost`, `onPageShown`): follows the rules, refuses outside sub-resources with a 403, cancels every TLS error, reads the door's `X-Console-Problem` header on a failed page load, and turns JavaScript off and stops loading for anything outside the origin.
- `PageLoad`: `begin()`, `fail()`, `finish(isInside)`, true once per load that finished inside the origin with no main-frame failure; the client then calls `onPageShown`. Pure, unit tested.
- `lockDown(webView, version)`: JavaScript off until `loadConsolePage`, DOM storage on (the page's `sessionStorage`), no file or content access, no mixed content, no new windows, no geolocation, debugging off, and `SignalGlassesApp/<version>` added to the user agent (the console's `appAgent.ts` looks for `SignalGlassesApp/`).
- `loadConsolePage(webView, client, rules, url)`: sets the rules, turns JavaScript on only for the paired origin, and loads it.

No `addJavascriptInterface` anywhere: the page reaches native code only through the bridge and sign-in links.

Depends on: `console`, OkHttp's `HttpUrl`, `android.webkit`.
