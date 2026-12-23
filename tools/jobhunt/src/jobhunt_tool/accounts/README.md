# accounts

The Linux side of `account.ps1`: passwords for the throwaway job-site accounts the run makes.
Never for the owner's real logins.

## Public API

- `account_line(site, confirm=False, email=None)`: the JSON line `jobhunt account` prints. With no
  `email`, a new entry takes `config.toml`'s `[applicant] account_email`.
- `list_hosts()`: `(host, status)` pairs, no passwords.

## Files

- `.state/accounts.json` (0600): passwords sealed with AES-256-GCM, the host as entropy.
- `~/.local/share/signal/jobhunt-accounts.key` (0600): the key. No keyring, so runs never prompt.
  A lost key is never replaced while entries exist.

Depends on `jobhunt_tool.paths`, `signal_jsonstate` (lock) and `cryptography` (Linux only).
