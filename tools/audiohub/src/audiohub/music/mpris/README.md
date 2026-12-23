# audiohub.music.mpris

The Linux media controls (MPRIS, over the session D-Bus) backend for `audiohub.music`, driven through `playerctl`. It needs no login, no Premium and no network, and it works with any player that registers on the bus (Spotify, browsers, ...).

## Public API (`from audiohub.music.mpris import ...`)

- `MprisController()`
  - `play()`, `pause()`, `toggle()`, `next()`, `previous()` and `now_playing()`, with the same behaviour as `SmtcController`. Volume, search, Liked Songs and queue raise `UnsupportedOperation`.
  - Controls a player with "spotify" in its name, else the first playing one, else the first.
  - With no player, commands raise `MusicUnavailable(NO_SESSION)` and `now_playing()` returns None.
  - `pause()` sends nothing unless the player is playing, then re-reads the status up to 3 times.
  - `now_playing()`'s `source` is `mpris:<instance>`.

## Files

| File | Contents |
|---|---|
| `controller.py` | `MprisController` |
| `playerctl.py` | runs `playerctl` with a 3 s limit, killed on timeout or cancel |

## Dependencies

- Programs: `playerctl`.
- Inside audiohub: `audiohub.music` errors and `NowPlaying`.
