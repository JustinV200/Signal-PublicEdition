# pairing

The hub's token link: parsing what the owner pastes, and keeping it.

Public API:
- `PairingLink.parse(text)`: finds `https://<host>/?token=T` in pasted text (the bare link or the whole `on the phone: ...` line) and gives `loginUrl`, `socketUrl` (`wss://<host>/ws`) and `origin` (`https://<host>`, port only if not 443). Plain Kotlin, unit tested.
- `PairingStore(context)`: `load()` / `save(link)` in app-private SharedPreferences (excluded from backups by the manifest).

Depends on: OkHttp's `HttpUrl`, Android `SharedPreferences`.
