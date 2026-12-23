# key

The repo's key, `.state/key.txt`: 32 base32 characters. It protects the off-PC copy only. A new
one is never made while a repo exists.

- `ensure_key(paths)`, `read_key(paths)`, `save_key(paths, key)`, `normalize_key`, `format_key`
- `register`: `backup key show` and `key enter`, both terminal only. A matching `show` sets
  `key_copied` in `status.json`, under `paths.status_lock`.

Depends on `engine`, `private`, `paths`, `errors` and `signal-jsonstate`.
