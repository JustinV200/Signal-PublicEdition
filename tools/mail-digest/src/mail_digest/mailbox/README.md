# mail_digest.mailbox

Step 2 of the mail digest routine, done by the runner instead of the model: list the accounts, search each `ok` account's window with paging, and say which accounts completed. The model gets the messages in its run context and only reads and triages them.

## Public API (`from mail_digest.mailbox import ...`)

- `gather_mail(client, windows)` returns `GatheredMail(messages, completed, problems)`.
  - An alias the mail tool doesn't list is skipped quietly. One whose status isn't `ok` becomes an `AccountProblem(alias, status)` (the runner speaks a sign-in reminder for `needs re-auth` and `error`).
  - Each `ok` account's window is searched with `after:<after> before:<before>` and 50 results a page, newest first. While a page comes back with 45 or more (the mail tool drops messages deleted mid-search, so a slightly short page may still mean more), the next search ends a minute after the oldest date on it (dates are to the minute). Pages overlap by that minute and messages are kept once by id, so it takes about one search per 45 messages.
  - A failed search, a full page that can't move back (no dates, or 50 messages in one minute), or more than 40 searches for one account leaves the account out of `completed` with none of its messages, so its window doesn't move and the next run fetches it again. It's also an `AccountProblem(alias, SEARCH_FAILED)`, which the runner speaks at most weekly.
  - Raises `MailToolError` if the accounts can't be listed at all (the run then fails).
- `MailClient`: the `accounts()` and `search(alias, query, max_results)` interface, faked in tests.
- `CliMailClient(command=MAIL_COMMAND)`: the real one, running `mail accounts` and `mail search` from `tools/mail` (`uv run --frozen --no-sync`, hidden, 120 s timeout, with `PYTHONIOENCODING=utf-8` from `child_env` so non-ASCII mail isn't garbled). An account row is read from its start (alias, email, status), so odd detail text after it can't hide the status. Search results keep only `id`, `thread_id`, `date`, `from`, `to`, `subject`, `snippet` and `labels`; the mail tool has already wrapped the email-derived ones in `<untrusted_email_content>`.

- `load_aliases(known, path=None)` reads `[accounts] aliases` from `mail-digest.toml` and never raises. With no usable list it gives every `known` one (those the mail tool lists, plus those the state file has a window for), so an account never drops out because the setting is missing.
- `load_triage(path=None)` reads the owner's `[triage]` rules (`skip_senders`, `always_senders`) from `mail-digest.toml` and never raises: each entry is an address or an `@domain` (which covers subdomains), anything else is dropped with a warning, and an entry in both lists counts as always.
- `apply_triage(mail, triage)` returns `(GatheredMail, removed)`: skipped senders' messages are removed before the model sees them, and always senders' messages get `"owner_rule": "always"` (a field the runner adds). The sender is the real address parsed from `from`, so a display name that looks like an address can't match. `completed` and `problems` are unchanged.
- `Triage(skip, always)`: the two rule sets.

## Files

`accounts.py`, `client.py`, `gather.py`, `triage.py`.

## Dependencies

`mail_digest.settings`, `mail_digest.child_env`, `mail_digest.memory` (the `Window` type). Standard library only.
