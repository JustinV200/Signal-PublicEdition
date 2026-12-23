# connection

The client side of audiohub's phone bridge, behaving like the browser page's `Session` in `tools/audiohub/src/audiohub/phone/page/app.js`.

Public API:
- `HubConnection(link, listener)`: `start()`, `stop()`, `sendMic(pcm)`, `sendPlayed(id)`. Logs in (`GET /?token=T`, keeps the `audiohub_phone` cookie), opens `wss://<host>/ws` with that cookie and `Origin: https://<host>`, and reconnects with backoff. Close code 4000 (replaced) and HTTP 403 (refused) stop it instead.
- `HubListener`: `onState`, `onSpeech`, `onStopSpeech`, `onStatus`.
- `ConnectionState`: the states with their words for the UI; `isTerminal` for Refused and Replaced.
- `Backoff`: 1 s doubling to 15 s, reset on open. Plain Kotlin, unit tested.
- `logIn(client, link)` / `LoginResult`: the token login; `loginResultFor(code, headers, url)` is its pure, unit-tested reading of the reply.
- `stateAfterClose(code)`: 4000 -> Replaced, 403 -> Refused, anything else -> reconnect. Unit tested.

Depends on: `protocol`, `pairing`, OkHttp.
