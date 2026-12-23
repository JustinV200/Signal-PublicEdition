# service

Keeps the bridge running with the screen off.

Public API:
- `BridgeService.start(context)` / `stop(context)` / `stopIntent(context)`: the foreground service (type `microphone`) holding one `BridgeSession` and a partial wake lock. Start it only while the activity is visible (Android 14+ rule for mic services). It stops itself on Stop, a refused link, a takeover by another phone or a dead mic.
- `BridgeSession(context, link, onEnd)`: wires `audio` and `connection` for one run.
- `BridgeStatus` / `BridgeSnapshot`: the latest state as text, observed by the activity and the notification on the main thread.
- `BridgeNotification`: the ongoing notification with a Stop button.

Depends on: `audio`, `connection`, `pairing`. The notification opens the bridge screen by class name (`ui.BridgeActivity`), so nothing here imports `ui`.
