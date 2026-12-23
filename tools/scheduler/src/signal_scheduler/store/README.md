# store

The scheduler's state files in `.state/`: `items.json` (changed only under an OS file lock, written atomically), the write token, and the run queue (`run-requests/`).

- **API:** `ItemStore` (load, get, add, edit, set_paused, delete), `StoreError`, `UnknownItemError`, `InvalidItemError`, `file_lock`, `LockTimeoutError`, `write_atomic`, `write_new_token`, `read_token`, `refuse_write`, `TOKEN_ENV`, `queue_run`.
- **Depends on:** `items`, `checks`.
