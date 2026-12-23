# rcs_tool.pairing

Pairing with the owner's phone, and the at-rest protection of the Google session gmcli saves.

## Public API

- `pair(engine, paths, PairSteps(lock_store, reset_watermark, is_daemon_running)) -> exit code`: refuse with `DaemonRunningError` while the daemon runs (its sync would race the new session), then lock the store, `gmcli auth` (on this console, so the emoji shows), lock again, the first `gmcli sync`, then reset the watermark. A failed auth returns its exit code and runs nothing else. gmcli keeps the old session on failure, and rcs deletes nothing.
- `restrict_store(store)`: create the store and make it owner-only: inheritance removed, full control for this user with `(OI)(CI)`, existing children reset to inherit. Raises `AclError`. The icacls sequence is copied from `tools/mail`.
- `is_owner_only(path) -> bool | None`: the `rcs status` check (None when it can't tell).
- `disk_encryption_state(folder)`: whether the disk under `folder` is encrypted.
  - Windows (`bitlocker.py`): `on`, `off`, `encrypting`, `decrypting`, `suspended` or `unknown`. It reads the Shell's `System.Volume.BitLockerProtection`, because `manage-bde -status` needs admin.
  - Linux (`luks.py`): `on`, `off` or `unknown`, from `findmnt` and `lsblk`. Unknown: a source that isn't under `/dev`, btrfs or RAID over devices that differ or number more than one, dm-crypt without a LUKS header, loop devices, a missing or failing program.

## Depends on

`rcs_tool.config`, `rcs_tool.engine`, Windows `icacls` and `powershell`; Linux `findmnt` and `lsblk` (util-linux).
