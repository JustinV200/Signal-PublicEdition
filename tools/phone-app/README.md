# phone-app

The Signal Android app (this tool used to be called `glasses`).

An Android app (Android 10+) with two screens:

- **The console** (the launcher, `ConsoleActivity`): the Signal console's phone page, served by the console's phone door over Tailscale and shown in a locked-down WebView. Only pairing and "can't reach the PC" are native screens.
- **The voice bridge** (`BridgeActivity`): runs audiohub's phone bridge without the browser page, opened from the page's Voice tab ("Phone mic and glasses").

**Target hardware:** any Bluetooth headset or glasses with a mic, paired with an Android phone (Android 10 or newer).

For the bridge: the browser page from `audiohub run --phone` ([tools/audiohub/PHONE.md](../audiohub/PHONE.md)) only works while the screen is on and the page is in front. This app does the same job from a foreground service, so it keeps working with the screen off and the phone in a pocket:

- To the app the glasses are a plain Bluetooth headset. It opens their mic over HFP/SCO, streams it to audiohub at 16 kHz and plays Claude's replies back through them.
- Whisper, the wake phrase, the voice brain, Kokoro and every MCP tool still run on the PC. Nothing changes on the PC side.
- No glasses maker's SDK in this phase.

It talks to the hub only over the `/ws` wire protocol and to the console only over HTTPS, so it shares no code with either (`tools/` stay standalone).

```
glasses mic --HFP--> MicStreamer --16 kHz int16--> HubConnection --wss /ws--> audiohub
glasses speakers <-- SpeechPlayer <--<id><rate> + PCM-- HubConnection <------- audiohub
```

## Setup

### One-time

1. **For the voice bridge, do PHONE.md's one-time steps**: Tailscale on the PC and the phone, `tailscale serve`, and `[phone] allowed_hosts` and `owner_login` in `audiohub.toml`. Sign the phone in with the `owner_login` account. The app uses the same `https://<pc>.<tailnet>.ts.net/` address as the page.
2. **Install Android Studio** (it bundles the JDK and downloads the Android SDK and Gradle itself): https://developer.android.com/studio
3. **Open the project.** Use *File > Open* and pick `tools/phone-app`, then let Gradle sync.
   - The Gradle wrapper is committed (Gradle 8.11.1), so Studio and command-line builds use that Gradle and no separate install is needed. On Windows, command-line builds use `gradlew.bat`.
4. **Turn on USB debugging on the phone.** Open *Settings > About phone*, tap *Build number* seven times, then turn on *Developer options > USB debugging*. Plug the phone in and accept the prompt.
5. **Run the app.** Press Run (the `app` configuration). Studio builds a debug APK and installs it.
6. **Pair the glasses with the phone** (through the maker's app, if they have one) and unpair them from the PC, so the phone gets their audio.
7. **On the voice bridge screen, tap "Allow running in the background"** and allow it. The screen shows "Battery optimisation: off for this app" once it's done. Some phones (Samsung, Xiaomi, OnePlus) have their own battery killers too. Set the app to "Unrestricted" or "No restrictions" in its app settings.

### Build on Linux (Arch)

This replaces only setup steps 2, 3 and 5 above; steps 1, 4, 6 and 7 still apply. No Android Studio or Gradle install is needed, only a JDK and the SDK. `ANDROID_HOME` must be set (or `sdk.dir` in the gitignored `local.properties`).

SDK setup, once:

```bash
sudo pacman -S --needed jdk17-openjdk unzip
export ANDROID_HOME=~/Android/Sdk JAVA_HOME=/usr/lib/jvm/java-17-openjdk
mkdir -p "$ANDROID_HOME/cmdline-tools" && cd "$(mktemp -d)"
curl -sSLO https://dl.google.com/android/repository/commandlinetools-linux-13114758_latest.zip
# Google publishes only a SHA-1. This SHA-256 is of the file that matched it.
echo "7ec965280a073311c339e571cd5de778b9975026cfcbe79f2b1cdcb1e15317ee  commandlinetools-linux-13114758_latest.zip" | sha256sum -c &&
unzip -q commandlinetools-linux-13114758_latest.zip
mv cmdline-tools "$ANDROID_HOME/cmdline-tools/latest"
SM="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
yes | "$SM" --licenses
"$SM" "platform-tools" "platforms;android-35" "build-tools;34.0.0"
```

Build and test, from `tools/phone-app`, with both variables still set:

```bash
./gradlew --no-daemon testDebugUnitTest assembleDebug
# app/build/outputs/apk/debug/app-debug.apk
```

Install it on the phone, plugged in with USB debugging on:

```bash
"$ANDROID_HOME/platform-tools/adb" install -r app/build/outputs/apk/debug/app-debug.apk
```

### The console screen (once per phone)

1. **Turn phone access on, at the PC.** Follow "Turning it on" in the console README's "Phone access" section ([tools/console/README.md](../console/README.md)): Tailscale on the phone, `console phone enable`, then `tailscale serve --bg --https=8443 http://127.0.0.1:8791`. Those are the owner's own steps; agents never run them.
2. **Get a pairing link.** From the repo root: `uv run --project tools/console --frozen --no-sync console phone pair --label phone`. It prints `https://<pc>.<tailnet>.ts.net:8443/#pair=<key>`, good once, for 10 minutes. To have it texted instead, an agent can run it with `--link-only` and send that line with `rcs_notify`.
3. **Pair.** Open the app. It shows "This phone isn't paired." Copy the link (or the whole text it came in), paste it and tap **Pair**. The field is cleared at once.
   - *Or tap the link in the text.* The app is registered for `https://*.ts.net:8443` links, but Android 12+ only sends unverified links to an app you allow: *Settings > Apps > Signal > Open by default > Add link*, then tick the `*.ts.net` entry. Tapping the link then opens the app with "Opened with a pairing link for <host>. Tap Pair to use it." It never pairs by itself, names the host Pair will use, and warns when that isn't the PC you're paired to, so someone else's link can't pair you to their PC without your tap. Without that setting the link opens in the browser; long-press it, copy it and paste it instead.
4. The app trades the key for a **device token**, keeps it in its private storage (never in the page, never in backups) and opens the page. From then on it opens straight to Home, across console restarts, phone reboots and idle days. A token unused for 30 days stops working.

What it shows instead of the page, always in words:

- "Connecting to the PC…" while it asks for a login key.
- "Can't reach the PC. Tailscale may be off on this phone, or the PC is off or asleep." with "Trying again in N s." (1 s doubling to 15 s), and **Try again**, **Open Tailscale**, **Open the voice bridge** and **Pair again**.
- "The PC answered, but phone access is off (or the console isn't running)." when `tailscale serve` answers 502.
- "Phone sign-in is locked for 10 minutes after too many wrong keys.", "The PC turned this phone away: ..." (wrong Tailscale login or address) and "The PC's HTTPS certificate wasn't valid, ..." on the same screen.
- After `console phone revoke`, at its next sign-in: the pairing screen with "This phone isn't paired: the PC unpaired it, or it went 30 days unused. Pair it again."

Pairing again replaces the phone's pairing; the old device stays listed on the PC until `console phone revoke <label>` (or 30 days unused).

### The voice bridge, every time

1. On the PC, from `tools/audiohub`: `uv run audiohub run --phone`. It prints `phone: on the phone: https://<pc>.<tailnet>.ts.net/?token=...`. `uv run audiohub phone-link` prints it again.
2. Get that link onto the phone (a note-to-self, say), copy it, paste it into the app and tap **Save link**. The app also accepts the whole printed line. It shows only the host afterwards, and the field is cleared.
3. Open the page's **Voice** tab and tap **Phone mic and glasses** (or **Open the voice bridge** on a native screen). Tap **Start**, and allow the microphone (and notifications) the first time. The screen and notification say what's happening in words:
   - "Connecting to the PC..."
   - "Connected to the PC. Listening."
   - "Not connected; retrying in N s."
   - the hub's own status ("listening", "thinking", ...)
   - the audio route ("Bluetooth headset: ...")
4. Lock the phone and talk: "Hey Claude, ...". Stop it from the app or from the notification's **Stop** button.

**After the hub restarts** it has a new token, and the app says "The PC refused the pairing link". Paste the new link from `audiohub phone-link`, save it and tap Start. If a new link is refused too, check `[phone] allowed_hosts` and `owner_login` on the PC, then restart the hub and use its new link.

## The console page (phase 3)

The source of truth is `tools/console/src/signal_console/server/remote/` (the phone door) and `tools/console/web/src/mobile/` (the page).

- **Pairing.** `POST https://<host>:8443/api/remote/pair {key}` answers `{token, label}` once. Every native call sends `Origin: https://<host>:8443`; `tailscale serve` adds the `Tailscale-User-Login` header the door checks.
- **Sign-in.** `POST /api/remote/login-key` with `X-Console-Device: <token>` answers a 60 s one-time `{key}`, and the WebView loads `https://<host>:8443/#k=<key>`. The page redeems the key itself and drops the fragment, as the desktop page does. Phone page sessions live only in the console's memory, at most 12 hours, so the app signs in again whenever the page's API calls get a 401 (when the page resyncs after a revoke or a console restart; at most once a minute, so it can't walk into the door's 5-wrong-keys lockout) and after 12 hours in the background. It doesn't ask for a key while the session may still be alive, so no unused key sits in the page's URL. The retry backoff resets only once the page has really loaded, so a page that keeps failing to load is retried at most every 15 s. A page already open just gets a new `#k=` fragment: a signed-out page redeems it on `hashchange`, while a signed-in page ignores it and the key expires unused after 60 s. The signed-out page also asks for a sign-in itself every 65 s (it goes to `signal-app://signin` and calls `/api/state`, whose 401 the app sees too), and after a page load fails the next load adds `?r=<n>` so it's a real navigation, not a jump within the error page. The door's own 503s (`X-Console-Problem: page-not-built` or `devices-unreadable`) get their own words, and neither ever unpairs the phone.
- **Locked down.** Only `https://<paired host>:<port>` loads inside, and only it gets JavaScript. `signal-app://bridge` opens the bridge screen and `signal-app://signin` (exact match) asks for a sign-in, as a 401 would; there's no JavaScript interface at all. Every other web link opens in the phone's browser, other schemes (`intent:`, `file:`, `javascript:`, ...) do nothing, and sub-resources from anywhere else are refused. No file or content access, no mixed content, no new windows, TLS errors always cancel, cleartext is off for the whole app, and WebView debugging is off. The user agent gets `SignalGlassesApp/<version>`, which is how the page knows to show the bridge row.
- **Back** goes to the previous tab (the page keeps a history entry per tab), then leaves the app. Rotation and the keyboard don't reload the page.
- The device token is in plain private app storage, not Keystore (there's no app lock). Anyone holding the unlocked phone can use the console from it; `console phone revoke` is the kill switch.

## The voice bridge (matches the browser page)

The source of truth is `tools/audiohub/src/audiohub/phone/` (`protocol.py`, `server.py`, `auth.py`, `link.py`, `page/app.js`, `page/player.js`, `page/mic-worklet.js`).

- **Login.** `GET https://<host>/?token=T` returns the `audiohub_phone` session cookie. That's the request the browser makes when you open the link. A 403 means a wrong or old token, a host that isn't allowed, or a Tailscale login that isn't `[phone] owner_login`, and the app stops rather than retrying.
- **Socket.** `wss://<host>/ws` with `Cookie: audiohub_phone=...` and `Origin: https://<host>`. The hub requires the page's own origin, port included.
- **Mic up.** Binary messages of 1024 int16 little-endian samples (64 ms) at 16 kHz mono. They're dropped while the hub says `{"type":"mic","on":false}` (half-duplex), and also while more than 64 KiB is waiting to send, so the audio never lags behind.
- **Speech down.** Binary `<uint32 id><uint32 rate>` little-endian, then int16 PCM. Chunks play back to back, and each is acked with `{"type":"played","id":N}` 0.3 s before it ends. An empty chunk is acked at once. `{"type":"stop"}`, or the socket closing, cuts all speech without acking it.
- **Status.** `{"type":"status","label":..,"detail":..}` is shown as text. Unknown message types are ignored.
- **Reconnect.** Waits start at 1 s and double up to 15 s, and reset once a socket opens. After 4 failures in a row the app asks whether the PC and hub are up. Close code 4000 (another phone or page took over) stops the bridge, like the page does.
- **Echo.** The mic uses the `VOICE_COMMUNICATION` source with the echo canceller, noise suppressor and gain control turned on, like the page's `getUserMedia` settings. Barge-in works as at the PC.

## Permissions

The console screen needs no permission beyond `INTERNET`; the `<queries>` entry for `com.tailscale.ipn` (the **Open Tailscale** button) isn't a permission.

| Permission | Why |
|---|---|
| `INTERNET` | The WebSocket to the hub and the console's phone door, over Tailscale. |
| `RECORD_AUDIO` | The glasses' mic. Asked for at the first Start. |
| `MODIFY_AUDIO_SETTINGS` | Communication mode and routing to the Bluetooth headset. |
| `BLUETOOTH` (Android 10-11 only) | `startBluetoothSco`, the only SCO route before Android 12. |
| `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_MICROPHONE` | Keep the mic open with the screen off. |
| `POST_NOTIFICATIONS` (13+) | The service notification and its Stop button. Optional: the bridge runs without it, the notification just stays hidden. |
| `WAKE_LOCK` | Keep the CPU awake for the socket and audio threads while the bridge runs. |
| `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` | The "Allow running in the background" button. Fine for a sideloaded app; the Play Store restricts it. |

`allowBackup` is off so the saved hub link and the console's device token stay out of cloud backups, and `res/xml/data_extraction_rules.xml` also keeps both (`pairing.xml`, `console.xml`) out of Android 12+ backups and device-to-device transfer.

## Code layout

`app/src/main/java/io/github/justinv200/glasses/` (the package keeps its old name so an installed app updates in place), one package per concern. Each has its own README.

| Package | What |
|---|---|
| `console` | The console's phone door: pairing link, device token, login keys, replies and their words. Mostly plain Kotlin, unit tested. |
| `webview` | The console page's WebView: the allow rules (unit tested), its client and its lock-down settings. |
| `protocol` | The `/ws` codec. Plain Kotlin, unit tested. |
| `pairing` | Parsing and saving audiohub's token link. |
| `connection` | The WebSocket client, login, backoff and connection states. |
| `audio` | Headset routing, mic capture, speech playback and ack timing. |
| `service` | The foreground service, session wiring, status and the notification. |
| `ui` | `ConsoleActivity` (the launcher), `BridgeActivity`, and their helpers. |

**Tests.** JVM unit tests live under `app/src/test/` and cover the codec, both links' parsing, the hub's login and close rules, backoff, ack timing, the console's replies and sign-in steps, and the WebView allow rules. Run them with Studio's *Run tests* on that folder, or `./gradlew test`. They don't need a phone.

## Versions

Pinned in `gradle/libs.versions.toml`:

| What | Version |
|---|---|
| Android Gradle Plugin | 8.7.3 |
| Gradle | 8.11.1 |
| Kotlin | 2.0.21 |
| compileSdk / targetSdk | 35 |
| minSdk | 29 (Android 10) |
| OkHttp | 4.12.0 |
| JUnit | 4.13.2 |
| org.json (tests only) | 20240303 |

If Android Studio offers to upgrade AGP, accepting is fine.

**Upgrading Gradle.** Run `./gradlew wrapper --gradle-version X --gradle-distribution-sha256-sum <sum>` twice, with the sum of the new `-bin.zip` from [Gradle's checksum page](https://gradle.org/release-checksums/). Then check `gradle/wrapper/gradle-wrapper.jar` against the Wrapper JAR checksum on the same page.

There's one runtime dependency, OkHttp, because Android has no WebSocket client. No AndroidX: the UI is a plain platform `Activity`.

## Known limits

- **Built and unit tested; not yet run on a phone.** Test on the actual phone first.
- **Console screen, unverified until it runs on the phone:** that the WebView reports the page's API 401s to `onReceivedHttpError` (if it doesn't, the signed-out page's own `signal-app://signin` link still asks, provided a JavaScript navigation to it reaches `shouldOverrideUrlLoading`); that a tapped link reaches the app with its `#pair=` fragment; that Serve answers 502 while the door is shut; that the page follows the phone's dark mode; the insets and keyboard on Android 10 and on 15. On-phone checklist: pair, send, rotate, keyboard, back button, dark and light, airplane mode, revoke; restart the console with the page open, and it should sign back in by itself (the real test of the 401 path); background the app, restart the console, return to it, and it should sign back in within a few seconds; Voice > Phone mic and glasses opens the bridge; leave it in the background overnight and check it signs in again in the morning.
- **Android can still kill it.** Some phones' battery killers stop background mic capture even with the exemption. Android 17 tightens background audio further.
- **No restart after a kill.** The service isn't restarted if Android kills it, because a mic service can't start from the background on Android 14+. Open the app and tap Start.
- **Start only works from the open app.** Android 14+ only lets a mic service start while the app is visible. The notification has Stop but no Start.
- **Call-quality audio.** While the bridge runs, the glasses use HFP, so music and other sound through them is mono call quality, and HFP all day costs glasses battery.
- **Mobile data.** Streaming all the time uses about 115 MB an hour.
- **New token each hub run.** The token changes every time the hub restarts, so you paste a new link each time.
- **One phone at a time.** Opening the browser page or another phone takes over, and this app stops.
- **The link is stored in plain private app storage**, not encrypted with Keystore. It's short-lived (one hub run), but anyone using one of your own Tailscale devices who has it can talk to Claude with your tools, so treat the phone accordingly.
- **The route is set once per Start.** If the glasses connect after Start, tap Stop and then Start. TODO: re-route when the communication device changes (`addOnCommunicationDeviceChangedListener` on 12+).
- **No camera QR scan yet.** Pairing is by pasting the link.

## Future work

Not built yet:

- **audiohub changes** (security-sensitive, owner reviews, not part of this app):
  1. A stable device credential: an optional `[phone] device_tokens` file the hub checks, so the app keeps working across hub restarts. Then move the stored secret into Keystore-backed storage.
  2. `POST /photo` (phase 2): a size-capped JPEG with the same auth, handed to the voice brain.
- **Phase 1.5:** phone-side VAD, so only speech segments are sent and data use drops. Also an offline Android-TTS "can't reach the PC" message.
- **Phase 2:** the glasses maker's SDK, where there is one (Meta's Wearables Device Access Toolkit, for its glasses). The capture button for push-to-talk and photos, photos to Claude through `POST /photo`, and a voice command on the glasses to launch the app. Optionally on-glasses speech-to-text and a low-fps camera stream. Several of these are beta or experimental in DAT. That's fine for a sideloaded app with Developer Mode.
