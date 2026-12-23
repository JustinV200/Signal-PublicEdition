"""A recovery code sealed on disk until its owner says they saved it.

Part of membership: create (join/host) and the hand-overs (admin) write it, admin reads it. One
file per recovery key, so a code that was never used can't overwrite the current one.
"""

import base64
import json
import secrets
from pathlib import Path

from signal_rooms.log.recovery import NewRecovery
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.paths import room_state_dir
from signal_rooms.secrets import protect, unprotect

CODE_DIR = "recovery-codes"
ENTROPY_BYTES = 16


def code_path(state_dir: Path, room_id: str, key: str) -> Path:
    """Where the code of recovery key `key` (hex) is sealed."""
    return room_state_dir(state_dir, room_id) / CODE_DIR / f"{key[:16]}.json"


def seal_code(state_dir: Path, room_id: str, fresh: NewRecovery) -> Path:
    """Seal `fresh.code` with the secret store; call it before storing the entry that commits it.

    Raises:
        OSError, SecretStoreError: it couldn't be sealed or written.
    """
    entropy = secrets.token_bytes(ENTROPY_BYTES)
    key = fresh.commit["public_key"]
    sealed = {
        "v": 1,
        "key": key,
        "entropy": base64.b64encode(entropy).decode(),
        "blob": base64.b64encode(protect(fresh.code.encode(), entropy)).decode(),
    }
    path = code_path(state_dir, room_id, key)
    write_json_atomic(path, sealed)
    return path


def unseal_code(path: Path) -> str:
    """The code sealed at `path`.

    Raises:
        OSError, ValueError, KeyError, SecretStoreError: it couldn't be read or opened.
    """
    sealed = json.loads(path.read_text(encoding="utf-8"))
    entropy = base64.b64decode(sealed["entropy"])
    return unprotect(base64.b64decode(sealed["blob"]), entropy).decode()
