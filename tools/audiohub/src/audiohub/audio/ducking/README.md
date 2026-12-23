# audiohub.audio.ducking

Lowers other apps' own volume (default `Spotify.exe`) while Claude speaks, then puts it back exactly: Windows per-app sessions, or PipeWire streams on Linux. It's a subpackage of `audiohub.audio`, which re-exports its API.

## Public API

- `Ducker(ducking_settings, state_path=DUCKING_STATE_PATH)`
  - `duck()` and `restore()` fade the target sessions down to `level` times their volume and back.
  - `ducked()` wraps both in a context manager and restores even when the body raises.
  - Neither ever raises. Both block for about `fade_ms`.
  - duck() and restore() share a lock, so they're safe from executor threads, and a restore never overtakes a duck that's still fading.
  - Everything is keyed by app id (the session identifier on Windows, the process name on Linux), which has no process id, so it still matches after Spotify restarts.
  - `duck()` captures each stream's level (and, on Linux, the balance of its channels) and fades all of an app's streams to `loudest * level`.
  - `restore()` sets every stream still ducking's back to its own original (a stream that wasn't there at capture gets the loudest one's). A level the user set meanwhile stays.
  - `duck()` leaves an app it already holds alone. Both fades and leftover recovery list the streams again after setting them, for ones that opened meanwhile: the fade down ducks every new one, the others put back those still ducking's.
  - Apps that have no session at restore time, or whose volume couldn't be set, become leftovers in `tools/audiohub/.cache/ducking.json`, because Windows (and WirePlumber on Linux) brings a restarted app back at its ducked level.
  - Leftovers are recovered when a `Ducker` is created (after a crash) and at the start of each duck. A stream is only put back while it's still at the saved ducked level, so a volume the user changed is left alone. An entry saved while a fade was running is marked `fading`, and any level between ducked and original counts, so an app that left or a hub that died mid-fade is restored too.
- `list_session_process_names()`: diagnostic list of the processes that have audio sessions.

## Limits

- If you set one stream of an app more than five times quieter than its loudest, another stream of that app that opens around speech can stay quiet until you turn it up.
- If you change an app's volume while Claude speaks and the app opens a new stream while the volume fades back up, the new stream gets the level from before the speech.

## Files

| File | Contents |
|---|---|
| `ducker.py` | `Ducker`: locking, capture, restore, leftover recovery |
| `fade.py` | linear multi-session fades |
| `saved_volumes.py` | the crash-safety state file |
| `stream_volumes.py` | captures, matches and sets the volumes of an app's streams |
| `app_session.py` | `AppSession` and `SessionVolume`, shared by both platforms |
| `backend.py` | picks the Windows or Linux session code |
| `sessions.py` | Windows: pycaw session lookup on every active render endpoint, plus per-thread COM init |
| `pulse_sessions.py` | Linux: playback streams through `pactl` |

## Dependencies

- Libraries: `pycaw`, `comtypes`, `psutil` (Windows).
- Programs on Linux: `pactl`.
- Inside audiohub: `audiohub.config` (`DuckingSettings`, `CACHE_DIR`), `audiohub.audio.pipewire`.
