# console

The app's side of the console's phone door (`tools/console/src/signal_console/server/remote/`): pairing, the device token, and asking for page login keys. Plain Kotlin apart from `ConsoleStore` and the `Log` call in `ConsoleClient`.

Public API:
- `ConsoleLink.parse(text)`: finds `https://<pc>.<tailnet>.ts.net:8443/#pair=<key>` in pasted or texted text. Only a `*.ts.net` https link with a `token_urlsafe` key passes, so the key never goes to a public host. Unit tested.
- `ConsoleAddress(host, port)`: `origin` (`https://<host>:<port>`, what the door's guard demands), `apiUrl(path)`, `pageUrl(loginKey, reloadMark = 0)` (`.../#k=<key>`, or `.../?r=<mark>#k=<key>` so a load after a failed one is a real navigation).
- `ConsoleClient`: `pair(link)` (`POST /api/remote/pair {key}`) and `loginKey(paired)` (`POST /api/remote/login-key` with `X-Console-Device`), both with the door's Origin and no redirects. Blocking; never throws for network errors.
- `ConsoleReply`, `pairReplyFor`, `loginKeyReplyFor`, `problemForStatus`: the door's answers read into Paired, LoginKey, NotPaired, BadPairingKey, LockedOut (429), TurnedAway (403), DoorShut (Serve's 502), PageRebuilding and PhonesFileUnreadable (the door's own 503s, told apart by `X-Console-Problem`; neither unpairs), Unreachable, BadCertificate or Odd. Unit tested.
- `signInStep(address, reply, reloadMark)`: ShowPage(url), Pair(words) (the token was refused: forget it) or Retry(words). `ReSignInGate`: at most one automatic sign-in a minute. Unit tested.
- `SignInController(host, nowMs)` / `SignInHost`: the console screen's sign-in lifecycle (ask for a key, follow the step, retry with `connection.Backoff`, reset it once the page has loaded, lost sessions through `ReSignInGate`, a new `?r=` mark after a failed load). The activity is the host (screens, the background call, the retry timer). Unit tested with a fake host.
- `problemWords`, `retryWords`, `CONNECTING_WORDS`: every state in words.
- `ConsoleStore(context)` / `PairedConsole`: the one pairing (host, port, device token, label) in private prefs `console.xml`, kept out of backups. Not Keystore-encrypted (there's no app lock).

Depends on: `connection` (`Backoff`), OkHttp, org.json (both on the device; tests use the real org.json), Android `SharedPreferences`.
