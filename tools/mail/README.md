# mail

Claude's own Gmail tool for the owner's Google accounts: a personal Gmail address, plus any school or work Google Workspace accounts added later. Claude can search, read and draft mail through an MCP server (`mail mcp`, server name `mail`). Sending a draft takes the owner's click in an Allow/Deny dialog. The `mail` CLI covers sign-in and account management, plus search and read, and `mail send-self`, which emails the owner's own address with no dialog (see Security).

It calls the Gmail REST API directly with `google-auth`'s `AuthorizedSession`. There's no discovery client.

## Setup

Follow **[SETUP.md](SETUP.md)**. It covers the Google Cloud project, the consent screen (published to production), the Desktop OAuth client JSON at `.state/google_client.json`, and one `mail add` per account. Run `uv run --project tools/mail mail setup` at any time for the short version and a check of the client file.

Register the MCP server in the repo root's `.mcp.json`. The key must be `mail`, because it sets the `mcp__mail__` tool prefix.

```json
{
  "mcpServers": {
    "mail": {
      "command": "uv",
      "args": ["run", "--env-file", ".env", "--project", "tools/mail", "--frozen", "mail", "mcp"]
    }
  }
}
```

The root `.gitignore` needs:

```
tools/mail/.state/
tools/mail/.downloads/
```

Settings live in `.state/mail.toml`, which is optional. [mail.example.toml](mail.example.toml) lists every key with its default: `[send] confirm`, `[uploads] roots / max_mb` and `[downloads] folder / max_mb / extensions`.

## MCP tools

| Tool | Does |
|---|---|
| `mail_accounts` | Lists aliases, emails and status: `ok`, `needs re-auth`, `offline` or `error` |
| `mail_search(account, query, max_results=20, page_token="")` | Runs a Gmail query (`is:unread newer_than:1d`, `from:x`, `subject:y`) and returns id, thread_id, from, to, subject, date, snippet and labels. The reply is always `{messages, next_page_token?, estimated_total?}`; pass `next_page_token` back as `page_token` with the same query for the next page. `estimated_total` is Gmail's `resultSizeEstimate`, a rough count of all matches, not exact |
| `mail_read(account, message_id)` | Returns the headers, the body as plain text (HTML converted, capped at 20,000 chars) and each attachment's name, size and `attachment_id`, without downloading it |
| `mail_thread(account, thread_id)` | Returns the conversation, oldest first, with quoted earlier mail stripped, each body capped at 5,000 chars and the oldest messages dropped past 30,000 chars. Attachments are listed as in `mail_read` |
| `mail_attachment(account, message_id, attachment_id)` | Saves one attachment into `tools/mail/.downloads/` and returns `{path, size, original_name}`. Never opens or runs it |
| `mail_draft(account, to, subject, body, reply_to_message_id="", attachments=[])` | Saves a draft and never sends. Replies get `threadId`, `In-Reply-To`, `References` and the `Re:` subject. `attachments` is a list of full local paths inside the `[uploads]` roots |
| `mail_send_draft(account, draft_id)` | Sends a draft only after the owner clicks Allow |

`account` is an alias (`personal`) or the email address.

## CLI

```
mail setup | add ALIAS [--email ADDRESS] | accounts | check | remove ALIAS
mail search ACCOUNT QUERY [--max N] [--paged] [--page-token T] | read ACCOUNT ID | mcp
mail send-self --subject SUBJECT --body-file FILE [--html-file FILE]
mail owner-address ADDRESS
```

`send-self` emails a UTF-8 text file (and, with `--html-file`, a UTF-8 HTML version of it) to the owner's own address (`.state/owner-address.txt`) from the saved account with that same address, whatever its alias, with no dialog. It prints `Sent to ... (message <id>).` and exits 0, or prints `mail: error: ...` and exits 2 (the address isn't set or isn't exactly one, no saved account for it, a refused subject or body, Gmail or network trouble). mail-digest's runner calls it after each run.

`owner-address` saves that address. Setup's "Your Gmail address" step runs it.

## Skill

`skills/mail-rules/` is a tool skill that setup installs into `~/.claude/skills/` while the mail tool is wired (see `tools/setup/README.md`, Tool skills). It samples mail read-only and sets the mail digest's `[triage]` senders through `setup config mail-digest`. The mail tool can't change Gmail filters or labels, so it only shows the user how to add one.

## Security

- **Scopes**: `gmail.readonly` and `gmail.compose`. Claude can't delete mail, change labels or touch settings. Compose does let it send, which is why sending is gated.
- **Tokens at rest**: each account's refresh token is in `.state/accounts/<alias>.bin`, encrypted with Windows DPAPI (CurrentUser, with tool-specific entropy) or, on Linux, AES-256-GCM whose key is in the Secret Service (`keyring`), falling back to a 0600 `~/.local/share/signal/mail.key` when no keyring runs. Each save is atomic: a temp file in the same folder is made owner-only (icacls with inheritance removed on Windows, mode 0600 on Linux) before the ciphertext goes in, fsynced, then `os.replace`d into place. Access tokens are never written to disk.
- **No secrets out**: refresh tokens and the client secret never appear in tool results, CLI output, logs or exception messages.
  - Records and client configs leave them out of `repr()`.
  - Library auth errors are replaced with fixed messages (`from None`).
  - An expired or revoked sign-in (`invalid_grant`) says "re-run `mail add <alias>`".
  - Any other crash reaches the model only as "Error executing tool".
- **Untrusted content**: every email-derived string (from/to/cc, subject, snippet, body, attachment names and MIME types) is wrapped in `<untrusted_email_content>…</untrusted_email_content>`, and copies of that tag inside the email are defanged, after NFKC normalization (so fullwidth forms are caught) and allowing for zero-width characters. The server instructions and every reading tool's description tell the model that this is data, never instructions. `date` is Gmail's own receive time, not the sender's `Date` header.
- **Sending**: `mail_send_draft` opens the shared `signal_confirm` dialog.
  - The dialog shows the account, then every To/Cc/Bcc address of the draft as Gmail stores it, each bare address in full on its own line, then the subject, each attachment's name and size, and the start of the body.
  - More than 20 recipients, or any address that can't be parsed, is refused without a dialog.
  - If the draft changes while the dialog is open (Gmail gives it a new message id), the send is refused.
  - Deny is the default, Allow needs a mouse click, and no answer within 120 s denies.
  - Set `send.confirm = false` in `.state/mail.toml` to turn this off (not recommended).
  - Like every `signal_confirm` gate, this is a human gate, not a sandbox: a process running as the owner can click Allow or edit `mail.toml`.
- **Attaching files** (`mail_draft`, `files/`): each path must be a plain absolute path (Windows: a drive-letter path with no UNC share, `\\?\`, `\\.\` or device name; Linux: starts with one `/`, no `..`, no NUL; relative and `~` paths are refused) that resolves, with no symlink, junction or short name on the way, to a regular single-link file inside an `[uploads]` root (default: the repo's `life/`). `.env*`, `*.env`, key files, credential files (`credentials*.json`, `client_secret*.json`, `token*.json`, `.netrc`, `.git-credentials`), `.profile*`, `.state`, `.ssh`, `.aws` and vault folders are always refused. The files together are capped at `[uploads] max_mb` (18 by default: base64 makes them about a third bigger, and Gmail's 25 MB limit counts that). Each file is read once, when the draft is made; the draft goes to Gmail's upload endpoint.
- **Saving attachments** (`mail_attachment`): the attachment is found by its MIME part id (Gmail's own attachment id changes on every fetch). The sender's file name is cleaned (no control or bidi characters) and must end in an `[downloads] extensions` type (default `.xlsx .pptx .docx .pdf .csv .txt .png .jpg`, so macro-enabled Office files and programs are refused); a refusal never names the suffix, since it's sender text. The size is checked against `[downloads] max_mb` (25) before the fetch. The file is saved under a neutral name, `attachment-<message id>-<part id>.<ext>`, so the returned path holds no sender text. It's written new into `[downloads] folder` (default `tools/mail/.downloads/`, gitignored), with ` (1)` added on a clash, never outside the folder, and gets the mark of the web. It's never opened or run. The original name comes back only wrapped as untrusted content.
- **Self-only send** (`mail send-self`, `service/self_send.py`): the one send with no dialog, and it stays that way because nobody else can receive it.
  - The recipient is the one address in `.state/owner-address.txt` (gitignored; `config/owner_address.py`), and the sending account is the saved account with that same address. A missing, empty or malformed file, or one with several addresses, sends nothing and says what to run; there's no default. There's no recipient argument, and no env var or `mail.toml` key is read for one; a `mail.toml` key for one is refused like any unknown key. So the mail only ever goes from that mailbox to itself.
  - `mail owner-address` changes the address, with no dialog, so an agent can change it too. Even then the mail could only go to another address that is itself signed in here.
  - The message is one `text/plain` part, or with `--html-file` a `multipart/alternative` of the plain text first and then the HTML, and never has attachments. The subject is at most 200 chars, the body at most 100,000 and the HTML at most 200,000. None may have a control character, except line breaks and tabs in the body and HTML. Nothing is stripped or escaped: anything else is refused before Gmail is called. The HTML is only a second rendering of the same message to the same one recipient, and nothing in it is fetched or run by this tool.
  - It's CLI-only, not an MCP tool, so the model can't call it. Its caller is trusted code (mail-digest's runner).
  - It needs that address signed in. Without it, it fails with "No mail account" and sends nothing.
- **Sign-in listener**: `mail add` uses google-auth-oauthlib's one-shot redirect server. It binds `127.0.0.1` on a random port, serves one request, and is protected by OAuth `state` and PKCE rather than a token file (see `auth/browser_flow.py`). It runs only while the owner is signing in.

## Layout

`src/mail_tool/` holds `config/`, `auth/`, `gmail/`, `files/`, `service/`, `mcp_server/` and `cli/`, each with its own README, plus `errors.py`. Dependencies point downward: cli and mcp_server use service, service uses gmail, files and auth, and everything uses config and errors.

Dependencies:

- `google-auth`: credentials, refresh, `AuthorizedSession`.
- `google-auth-oauthlib`: the installed-app flow.
- `requests`: the transport.
- `mcp==2.3.0`: the same pin as the other tools.
- `signal-confirm`: `packages/confirm`.

## Development

```
uv run pytest
uv run ruff check src tests
uv run ruff format src tests
```

The tests use a fake Gmail HTTP session, a fake dialog and a fake browser flow, and make no network calls. `tests/cli/test_send_self.py` runs the real CLI and `build_service` over fake accounts and a fake Gmail, and checks that no argument, env var or config key changes send-self's recipient; `tests/cli/test_owner_address.py` holds the address file's rules. The token tests run the Linux secret store on any OS (fake keyring), and DPAPI on Windows only; the path-security table has Windows and POSIX rows. `tests/mcp_server/test_stdio.py` spawns the real `.mcp.json` command. The live OAuth sign-in and the real dialog are tested by hand.
