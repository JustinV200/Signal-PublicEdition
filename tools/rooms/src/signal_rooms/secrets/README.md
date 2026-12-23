# secrets

`protect(secret, entropy)` and `unprotect(blob, entropy)`: DPAPI on Windows, keyring plus AES-GCM
on Linux (a 0600 key file when no Secret Service runs). A copy of mail's `auth/secrets/` (tools
stay standalone); the keyring entry is `rooms/aes-key/v1` and the fallback file `rooms.key`.
Errors are `SecretStoreError`, never holding a secret. Depends on `cryptography` and `keyring`.
