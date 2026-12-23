# vault

> **SECURITY-SENSITIVE: changes to this tool need the owner's review.**
> Agents can edit everything in `tools/vault`, and this code is what stands
> between an agent and the owner's passwords. Any change here (origin checks,
> field choice, exception handling, crypto, unlock, confirmation, the CLI's TTY
> check) must be reviewed by the owner before it's used with real credentials.
> An agent should never weaken a check to make a task work.

Local credential vault that logs Claude Code agents into the owner's accounts
**without any secret reaching the model**: not in tool results, logs,
exceptions or tracebacks. Design: `refdocs/research/password-vault.md`
(Option B, section 5 v1 defaults, and its "Implementation notes").

## Public API

`tools/browser` imports these in-process (`from vault import ...`):

```python
list_credentials() -> list[CredentialInfo]   # id, name, origins, username_hint only
async fill_login(page, credential_id, *, submit=False) -> FillResult   # FillResult(ok, reason)
async has_filled_fields(page) -> bool        # browser must block snapshot/screenshot while True
scrub(page, text) -> str                     # removes filled usernames/passwords from outbound text
async request_login_add(credential_id, name, origin) -> AddResult   # opens the vault's own window; AddResult(ok, reason, credential_id)
```

There is no API that returns a secret. `FillResult.reason` is one of `filled`,
`origin_mismatch`, `denied`, `locked`, `no_fields`, `not_found`, `tampered`,
`unsafe_environment`, `error` (see `vault/models.py`).

### What a fill does

1. Refuses if `DEBUG`, `DEBUG_FILE` or `PWDEBUG` is set at all (Playwright debug
   wildcards log fill values).
2. Finds exactly one visible `input[type=password]` across all frames, ignoring
   `autocomplete=new-password` fields in other forms, plus the username field in
   the same form. Refuses if that field's form (or root node, with no form) holds
   a `new-password` field, since that's a change-password form.
3. Checks the top-level origin and every frame from the field up to the top
   against the credential's registered origins: exact https scheme + host +
   port. about:blank, srcdoc, data: and blob: frames never match.
4. Asks the owner in a topmost Allow/Deny dialog (the shared `signal_confirm`,
   `packages/confirm`) showing the credential name and the live origin. Deny is
   the default, Allow has no keyboard shortcut, and it denies by itself after 60 s.
   Skipped for a credential whose policy is `confirm=never` (see Owner CLI).
5. Unlocks (Windows Hello prompt, or the passphrase dialog), unwraps the data
   key, decrypts this one record (AES-GCM; its AAD binds the origins), wipes the keys.
6. Re-checks origins on the same `ElementHandle`s and fills through them (a
   navigation in between makes the fill fail instead of landing on the new page).
7. Writes one audit line and returns a bare `FillResult`. Any exception,
   including Playwright's (which quote `fill("<value>")`), becomes
   `FillResult(False, "error")` and is never logged or re-raised.

## Owner CLI

Run these **yourself, in Windows Terminal, PowerShell or cmd** (not Git Bash,
which native Python sees as a pipe, and never through Claude Code):

```
uv run --project tools/vault vault init                      # Windows Hello (default)
uv run --project tools/vault vault init --unlock passphrase  # explicit fallback
uv run --project tools/vault vault add github --name GitHub --origin https://github.com
uv run --project tools/vault vault add github --name GitHub --origin https://github.com --username me
uv run --project tools/vault vault list
uv run --project tools/vault vault remove github
uv run --project tools/vault vault policy github --confirm never   # or: always
```

- `init` with Hello prompts three times (create the key, then sign twice to
  check signatures are deterministic). If Hello isn't available it fails; it
  never switches to the passphrase by itself.
- `import` is the one command that reads a pipe: `fleet migrate` feeds it jobhunt's
  job-site logins (`{"v":1,"logins":[{"site","username","password"}]}`) on a new PC.
  It refuses a terminal, unlocks once, adds each as `job-<site>` asking before every
  fill, skips what's already there, and prints only counts. With a Linux passphrase
  vault that's already unlocked for this login, it asks for nothing.
- `add`, `init`, `remove` and `policy` refuse unless stdin is an interactive terminal.
  `add` reads the username and password twice each with `getpass`, warns about
  excluded account kinds (email, SSO, financial, password managers,
  DNS/cloud, government/health, admin/recovery), and unlocks to save.
- `policy ID --confirm always|never` sets whether fills of that credential show
  the Allow/Deny dialog (default `always`; any unknown value also asks). It
  unlocks and re-keys the whole vault (like `remove`), since the policy is
  bound into each record's ciphertext: hand-editing store.json just breaks the
  record, and a saved copy of the record from before the change stops
  decrypting, so an agent can't switch it or roll it back. As with `remove`,
  a full copy of the old store.json still opens with the same unlock factor.
  **`never` leaves Windows Hello (or the passphrase) as the only owner gate
  for that credential.** Origin checks, the re-check before the fill and the
  audit log are unchanged; an auto-approved fill is logged with
  `"confirm": "auto"`.
- `remove` unlocks and re-seals the remaining credentials under a fresh data
  key, so the removed record pasted back alone no longer decrypts. The unlock
  factor doesn't change, though, so a full copy of the old store.json (or its
  old `wrapped_dek` pasted back) still opens with the same Hello key or
  passphrase. Removal is not a full revocation; change the site password too.
- `--username` skips the username prompt (usernames aren't secret). The password
  is always prompted: `--password`, `--pass`, `-p` and `--pw` are refused before
  parsing so a password never lands in shell history or error output.
- `--origin` given as a full https URL is cut down to its origin ("using origin ...").
- Internationalised hosts must be given in punycode (`xn--...`).
- There is no show/export command.

## Console and agent requests (`vault dialog`)

```
vault dialog add ID --name=NAME --origin=ORIGIN [--origin=...] [--confirm=always|never] [--via=page|agent]
vault dialog password ID [--via=page|agent]
vault dialog edit ID --name=NAME --origin=ORIGIN [--origin=...] --confirm=always|never [--via=page|agent]
vault dialog remove ID [--via=page|agent]
```

The console's Vault page and `request_login_add` (agents) run these. Always pass
each option as one `--opt=value` item (the password-flag guard refuses any argv
item starting with `-p`).

- `add` and `password` open the vault's **own tkinter window** (this process,
  topmost, centred, closes itself after 3 minutes). The owner types the username
  and password there; **Save** then asks Windows Hello (or the passphrase) and
  seals the login. Nothing secret is ever on argv, stdin, stdout, the console or
  an agent. `password` re-seals that one record without re-keying (an old copy of
  the record still decrypts, but only to the old, replaced password).
- `edit` (name, sites, fill policy; the id never changes) and `remove` show the
  Allow/Deny dialog (Deny is the default) spelling out the change, then Hello,
  then re-key the vault like `policy` and `remove`.
- Prints exactly one JSON line, `{"id", "name", "ok", "reason"}`, never a secret.
  Reasons: `added`, `password_changed`, `edited`, `removed` (ok), or `cancelled`,
  `timed_out`, `denied`, `locked`, `exists`, `not_found`, `unchanged`, `busy`,
  `no_vault`, `malformed`, `tampered`, `invalid`, `error`. Exit 0 when ok, else 1.
- **They skip the interactive-terminal check on purpose:** the secret never comes
  from argv or stdin, only from the vault's window, so nothing can be piped in.
  The owner's typing plus Hello (or the passphrase) is the gate.
- One vault window at a time (`dialog.lock`); a second request replies `busy`.
- `--via` is a label the caller states and is not verified; it appears in the
  window or dialog words and in the audit line. An agent (`--via=agent`) can't
  choose `--confirm=never`.
- `vault init` stays terminal-only: with no vault the reply is `no_vault`.

### Owner first-use checklist

From the Vault page: add a throwaway login (the window shows; Show password and
Generate work; Save, then Hello, then "Added"); try Cancel; change its password;
edit its sites (the Allow text shows old -> new); remove it (Allow, then Hello).
Then check `audit.jsonl` holds no username or password.

## Files

`%LOCALAPPDATA%\signal-vault\store.json` (ciphertext + metadata),
`audit.jsonl` (timestamp, event, credential id, origins, result, and `via` for
dialog changes; never secrets; events include `edit` and `password`) and
`dialog.lock` (empty; held while a vault window is open). All are outside the repo.

## Linux

Install `gnome-keyring` and `libsecret` (for `secret-tool`). Files live in
`$XDG_DATA_HOME/signal-vault` if that is set and absolute, else
`~/.local/share/signal-vault`; the folder is 0700 and every file 0600.

- `vault init` makes a passphrase vault (at least 12 characters). Run the other
  commands in any terminal of your own.
- **When it asks:** once per desktop login, at the first fill, add or change.
  The derived key (never the passphrase) is then kept in the keyring's in-memory
  session collection, so it is asked again after a logout, a reboot or a keyring
  restart. With no keyring, a hung one, or no desktop session, it asks every time.
  KWallet and KeePassXC have no such collection, so they ask every time too.
- The passphrase window runs in its own child process. With no desktop, or a
  stuck XWayland, it is killed and the fill answers `locked`. Fills from the
  browser need `DISPLAY` in its environment.
- A **wrong** passphrase is asked for again, three tries in all and 240 seconds
  for all of them; then the command or fill answers `locked`. Cancel ends it at
  once. A **forgotten** one can't be recovered: delete `store.json` and add the
  logins again.
- The `vault` command and the passphrase window leave no core dump, so a crash
  writes no secret to disk. The browser tool's process, which fills, isn't covered.
- A vault made on Windows can't be opened on Linux (and `store.json` can't be copied across).
- `vault policy ID --confirm never` shows the Allow/Deny dialog first.

Limits:

- While you are logged in, any program of yours can ask the keyring for the key.
  It is useless without `store.json`.
- After the first unlock, a `confirm=never` login fills with no owner step, and
  `vault policy` or `remove` in a terminal needs no new passphrase.
- With lingering on, the old entry stays in memory after logout (never matched
  again) until the keyring stops.
- There is no DPAPI counterpart: a copied store rests on the passphrase and scrypt.
- `XDG_DATA_HOME` must be the same for your terminal and for services.
- Hibernation writes the keyring's memory to disk unless the disk is encrypted.
- Someone must type the passphrase once after each boot.

## Layout

| Package | Purpose |
|---|---|
| `vault/api.py`, `models.py` | The public functions and result types |
| `vault/origin.py` | Origin parsing and exact matching |
| `vault/crypto/` | AES-GCM, HKDF, scrypt (explicit `maxmem`), DPAPI (ctypes), canonical AAD, wiping |
| `vault/store/` | store.json schema, codec, key hierarchy (KEK wraps DEK), record sealing |
| `vault/unlock/` | `Unlocker` interface; Windows Hello (`KeyCredentialManager`), passphrase + DPAPI, and on Linux a passphrase once per login |
| `vault/confirm/` | `Confirmer` interface; Allow/Deny dialog confirmer via `signal_confirm` (audiohub voice can be added here) |
| `vault/fill/` | Field finding, origin checks, the leak-proof fill step, snapshot gate, scrubber |
| `vault/cli/` | Owner-only `vault` command |
| `vault/cli/commands/dialog/` | `vault dialog add / password / edit / remove` |
| `vault/dialogs/` | The login window (tkinter), the reply line and the agent child process |
| `vault/audit.py`, `secret.py`, `paths.py`, `private_files.py`, `core_dumps.py` | Audit log, redacting `Secret` wrapper, data paths, private file modes, no core dumps |

Dependencies: `cryptography` (AES-GCM, HKDF; the stdlib has neither) and
pywinrt `winrt-*` 3.2.1 (Windows Hello, installed on Windows only). DPAPI and the passphrase dialog use
the stdlib (ctypes, tkinter). The fill confirmation comes from `signal_confirm`
(`packages/confirm`, stdlib only). Playwright is a dev dependency only; the
vault never imports it.

## Known limits

- **Windows Hello is untested end to end**; only `is_supported_async()` has been run.
  Before real use, the owner should run `vault init`, `vault add` and one fill, and confirm the prompt appears and a second fill unlocks.
- The login window (`vault/dialogs/login_window.py`) is checked by the owner on
  first use; no automated test opens it (tests use a fake window). The same-user
  limit below applies to it too.
- Same-user code (the agent's own shell) can still click the confirmation box,
  read process memory during a fill, or read the browser's DOM. The human
  factor (Hello or passphrase) is the gate. See the threat model in the design doc.
- Filled values stay in this process's memory (inside `Secret`) while the
  page is open, so `scrub` can catch them. Python can't wipe strings.
- TODO: username-first logins (no password field on the first page) return
  `no_fields`; v1 needs both on one page, or a password-only page.

## Tests

```
uv run pytest                 # Windows: headless Edge (channel msedge), no browser download
uv run playwright install chromium   # Linux: once, then `uv run pytest`
```
