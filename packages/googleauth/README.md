# signal_googleauth (packages/googleauth)

Google OAuth plumbing for `tools/calendar`, built to be shared with `tools/mail`. Both use the one Desktop-app OAuth client at `tools/mail/.state/google_client.json` and keep their own encrypted refresh tokens.

## Public API (`from signal_googleauth import ...`)

- `load_client_config(path) -> ClientConfig`: reads the Desktop-app client JSON and checks it. Raises `ClientFileError` for a missing file, a Web client, missing fields, or a non-Google `token_uri`. It never echoes the file. `ClientConfig`'s `repr()` leaves out the secret.
- `run_browser_flow(client_path, scopes, login_hint, success_message) -> Credentials`: the installed-app flow in the default browser, on `127.0.0.1` (random port, 5 min timeout, `prompt=consent`). Cancel, timeout or partly granted scopes raise `SignInError`.
- `build_credentials(refresh_token, client, scopes) -> Credentials`: google-auth refreshes the access token, which stays in memory only.
- `protect(secret, entropy)` / `unprotect(blob, entropy)`: the secret store. Windows: DPAPI, CurrentUser scope (same format as before, so saved tokens still decrypt). Linux: AES-256-GCM, key in the Secret Service via `keyring` (service `signal`, user `googleauth/aes-key/v1`), or with no keyring running a 0600 file `~/.local/share/signal/googleauth.key` (refused if group/other bits are set or another user owns it). Each tool passes its own entropy (DPAPI entropy / GCM associated data) so blobs can't be swapped between tools. A key that already exists is always reused, wherever it lives, and `unprotect` never makes one. Contexts without D-Bus (SSH, a systemd unit without `DBUS_SESSION_BUS_ADDRESS`) only reach the file key, so tokens sealed with the keyring key won't open there. Linux blobs: version byte, 12-byte nonce, ciphertext + tag; the GCM associated data is the version byte plus the entropy. Failures, including tampered blobs and a locked keyring, raise `SecretStoreError` (also exported as `DpapiError`, the old name).
- `write_secret_atomically(path, blob)`: temp file in the same folder, locked to the owner with icacls (inheritance removed) before the bytes go in, fsynced, then `os.replace`d.
- `GoogleAuthError`: base of `ClientFileError` and `SignInError`. Messages are safe to show; library errors are replaced (`from None`) because they can carry token responses.

Each tool maps these errors onto its own (e.g. mail's `SetupError` and `AccountError`).

## Files

- `client_config.py`, `browser_flow.py`, `credentials.py`: the OAuth client, sign-in and credentials.
- `secrets/`: the secret store. `store.py` picks the backend and does AES-GCM; `windows_dpapi.py` is CryptProtectData/CryptUnprotectData via ctypes (originally from `tools/vault`); `linux_keyring.py` finds or makes the key; `key_file.py` is the 0600 fallback key file. Not a shared package (phase 2 plan D2): mail gets its own copy.
- `owner_acl.py`: `restrict_to_owner`, the icacls sequence (originally from `tools/sessions`).
- `secret_file.py`: the atomic owner-only write.
- `errors.py`: the error types.

`tools/mail`, `tools/vault` and `tools/sessions` keep their own copies of the store and the icacls sequence on purpose (tools stay standalone, phase 2 plan D2); mail copies this design in m1-l10.

## Depends on

`google-auth` and `google-auth-oauthlib` (same pins as the tools), `cryptography` (AES-GCM, same pin as `tools/vault`) and `keyring` (Secret Service on Linux; pulls in `secretstorage`/`jeepney` there). Add it with `uv add --editable ../../packages/googleauth`.

## Tests

`uv run --frozen pytest` (the DPAPI/ACL test runs on Windows only, the key-file mode test on POSIX only; the Linux store tests use a fake keyring and run everywhere).
