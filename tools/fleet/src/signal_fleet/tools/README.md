# tools/

What a move asks of Signal's other tools, each through its own command.

## Public API

- `run_tool`, `is_set_up`, `last_words`
- `send_rooms`, `receive_rooms`, `activate_identity`, `drop_identity`, `job_logins`,
  `import_logins`: secrets go through pipes only, never a command line, a file or a log.
- `backup_sources`, `record_handover`
- `keyforge_dirs`

## Depends on

`proc`, `errors`, `payload` (`Sources`).
