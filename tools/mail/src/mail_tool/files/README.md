# mail_tool.files

Local files for attachments, both ways. Pure: no Gmail calls.

## Public API

- `read_attachments(paths, UploadSettings) -> [CheckedFile(name, data, mime)]`: checks and reads each file `mail_draft` attaches, once, under one total `max_mb` cap. `read_checked_file(path, roots, max_bytes)` is the per-file check, copied from tools/browser's `actions/local_files` (tools stay standalone):
  - a plain absolute path, checked before any disk access. Windows: a drive-letter path, no UNC share, no `\\?\` or `\\.\`, no device name (`nul.txt`, `CON .log`), no `:` past the drive. Linux: one leading `/`, no `..` part, no NUL byte (relative and `~` paths are refused);
  - inside an `[uploads]` root, lexically and again after resolving;
  - no symlink, junction or other reparse point anywhere on the path (lstat from the drive down), and no 8.3 short name;
  - never `.env*`, `*.env`, a key file (`.pem`, `.key`, `.pfx`, `id_rsa`...), a credential file (`credentials*.json`, `client_secret*.json`, `token*.json`, `.netrc`, `.git-credentials`), `.profile*`, `.state`, `.ssh`, `.aws` or a folder with "vault" in its name;
  - a regular file with one hard link, opened once and checked to be the same file the path checks saw.
  - The MIME type comes from Python's own table plus the Office formats, not the Windows registry (which calls `.csv` `application/vnd.ms-excel` when Excel is installed).
- `safe_file_name(name)`: the sender's attachment name made safe (no separators, forbidden, control or bidi characters, no leading or trailing dots, no device names, at most 120 chars).
- `allowed_suffix(name, extensions)`: returns the lower-cased last suffix if it's on the `[downloads] extensions` allowlist, else refuses with "that file type isn't saved", never naming the suffix, since it's sender text.
- `save_new_file(folder, name, data)`: writes a new file, adding ` (1)`, ` (2)`... on a clash, refuses a name that resolves outside the folder, and adds, on Windows only, the mark of the web (zone 3) so Office opens it in Protected View.

Refusals raise `FileRefused` and never echo file content.

## Depends on

The standard library, `mail_tool.config` and `mail_tool.errors`.
