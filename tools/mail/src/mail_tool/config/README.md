# mail_tool.config

Where the mail tool keeps its files, and its settings.

## Public API

- Paths: `TOOL_ROOT`, `REPO_ROOT`, `STATE_DIR` (`tools/mail/.state/`, gitignored), `CLIENT_SECRETS_PATH` (`.state/google_client.json`), `ACCOUNTS_DIR` (`.state/accounts/`), `CONFIG_PATH` (`.state/mail.toml`), `OWNER_ADDRESS_PATH` (`.state/owner-address.txt`). `resolve_tool_path(value)` makes a config folder absolute (relative to `TOOL_ROOT`).
- `Settings(send_confirm=True, uploads=UploadSettings(), downloads=DownloadSettings())` and `load_settings(path=CONFIG_PATH)`. The file is optional; an unknown section or key, a wrong type, a `max_mb` outside (0, 25], an extension not like `.pdf`, or a folder that's a network share (`\\server\...`) raises `SetupError`.
  - `UploadSettings(roots=("../../life",), max_mb=18.0)`: where `mail_draft` attachments may come from, and the cap on them together. 18, not 25: base64 makes attachments about a third bigger in the sent message, and Gmail's 25 MB limit counts that.
  - `DownloadSettings(folder=".downloads", max_mb=25.0, extensions=(".xlsx", ".pptx", ".docx", ".pdf", ".csv", ".txt", ".png", ".jpg"))`: where `mail_attachment` saves, its size cap and the type allowlist.
- `load_owner_address()`: the owner's own address, the self-only send's recipient. Raises `SetupError` saying what to run (`SET_COMMAND`) unless the file holds exactly one plain address. `parse_owner_address(text)` is the same check on text.

Every key with its default is in [mail.example.toml](../../../mail.example.toml).

## Depends on

The standard library, and `mail_tool.errors`.
