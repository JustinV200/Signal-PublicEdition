# ui

The app's screens.

Public API:
- `ConsoleActivity`: the launcher. Shows the console's phone page in a WebView (`webview`), and the native pairing and "can't reach the PC" screens (`console` for the calls and words). Pairs from a pasted link or a `#pair=` link Android opens it with (offered with its host named, and a warning when that isn't the paired PC; never automatic, used once, dropped when the pairing screen is left), and hosts `console.SignInController`, which signs the page in with a one-time `#k=` key, retries with a backoff reset only once the page has really loaded, signs in again on a 401 from the page's API or its `signal-app://signin` link (not while a sign-in is on its way), and goes back to pairing when the PC refuses the device token. The activity also signs in again after 12 hours in the background. The page's `signal-app://bridge` link opens `BridgeActivity`.
- `ConsoleScreens` / `ConsoleScreen`: the three views of `activity_console.xml` and which one shows.
- `BridgeActivity` (was `MainActivity`): the voice bridge screen, not exported. Shows `BridgeStatus` in words (connection, hub status, audio route), Start/Stop, the pasted audiohub link (saved through `PairingStore`, only the host is shown) and the battery exemption state.
- `Permissions.kt`: `missingPermissions`, `hasMicPermission`, `batteryStatusText`, `requestBatteryExemption`.
- `OtherApps.kt`: `openTailscale(activity)` and `appVersion(context)`.
- `Insets.kt`: `padForBarsAndKeyboard(activity, root)`, edge to edge on Android 11+ with the keyboard inset.

Depends on: `console`, `webview`, `pairing`, `service`.
