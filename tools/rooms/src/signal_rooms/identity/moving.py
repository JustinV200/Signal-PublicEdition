"""Moving an install's identity to another PC (`fleet migrate`): send, receive, activate, drop.

Part of identity/. `send_identity` opens every sealed file (both seeds, each recovery code, the
relay key) into one bundle that only ever travels through pipes. `receive_identity` reseals all of
it for this PC into `identity.arriving.json`, which nothing else reads, and `activate_identity`
writes the real files, identity.json last. The caller holds the daemon's lock; none is taken here.
"""

import base64
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from signal_rooms.identity import keys
from signal_rooms.identity.keys import ARRIVING_FILE, MOVED_FILE
from signal_rooms.owner_only import replace_file, restrict_to_owner
from signal_rooms.paths import room_state_dir
from signal_rooms.secrets import SecretStoreError, protect

# membership and member_relay are imported inside functions: both packages import identity.

BUNDLE_VERSION = 1
# seal_code names a code after the first 16 hex characters of its recovery key.
CODE_FILE_PATTERN = re.compile(r"[0-9a-f]{16}\.json")
PUBLIC_KEY_PATTERN = re.compile(r"[0-9a-f]{64}")


def send_identity(state_dir: Path) -> dict[str, Any]:
    """Everything sealed in `state_dir`, opened: the bundle for `receive_identity`.

    Raises:
        IdentityError: No identity.json, or a sealed file won't open (named in the message).
    """
    records = keys._read_records(state_dir)
    try:
        identity = keys.load_identity(state_dir)
        seeds = (
            identity.identity_key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()),
            identity.endpoint_seed(),
        )
    except SecretStoreError as error:
        raise _cannot_open(state_dir / keys.IDENTITY_FILE, error) from None
    sent = {
        name: {
            "alg": record.alg,
            "v": record.v,
            "public_key": record.public_key,
            "created": record.created,
            "secret": _text(seed),
        }
        for name, record, seed in zip(("identity", "endpoint"), records, seeds, strict=True)
    }
    codes = [_open_code(path) for path in _code_files(state_dir)]
    return {"v": BUNDLE_VERSION, **sent, "codes": codes, "relay": _open_relay(state_dir)}


def receive_identity(state_dir: Path, bundle: Any) -> None:
    """Reseal `bundle` for this PC into identity.arriving.json, replacing an earlier one.

    Raises:
        IdentityError: An identity is already here, the bundle is malformed, or a seed doesn't
            give its public key.
        SecretStoreError: The secret store couldn't seal.
        OSError: The file couldn't be written.
    """
    if keys.has_identity(state_dir):
        raise keys.IdentityError("This install already has an identity; it isn't replaced.")
    try:
        if bundle["v"] != BUNDLE_VERSION:
            raise keys.IdentityError("The identity bundle is of an unknown version.")
        arriving = {
            "v": BUNDLE_VERSION,
            "identity": {
                "v": keys.FILE_VERSION,
                "identity": _reseal_key(bundle["identity"], keys.IDENTITY_ENTROPY),
                "endpoint": _reseal_key(bundle["endpoint"], keys.ENDPOINT_ENTROPY),
            },
            "codes": [_reseal_code(state_dir, code) for code in bundle["codes"]],
            "relay": None if bundle["relay"] is None else _reseal_relay(bundle["relay"]),
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        # `from None`: the original message could quote a secret.
        raise keys.IdentityError("The identity bundle is malformed.") from None
    _write_durably(state_dir / ARRIVING_FILE, arriving)


def activate_identity(state_dir: Path) -> None:
    """Make the arrived identity this install's own. Safe to repeat after a crash.

    With nothing arriving but an identity here, only checks it opens and tidies
    identity.moved.json.

    Raises:
        IdentityError: Nothing to activate, a different identity is already active, or a file
            is malformed.
        SecretStoreError, OSError: The identity couldn't be opened or written.
    """
    arriving_path = state_dir / ARRIVING_FILE
    if arriving_path.is_file():
        _place(state_dir, arriving_path)
        arriving_path.unlink()
    elif not keys.has_identity(state_dir):
        raise keys.IdentityError("There's no identity to activate.")
    active = keys.load_identity(state_dir).identity_public_key
    _tidy_moved(state_dir, active)


def drop_arriving(state_dir: Path) -> None:
    """Delete identity.arriving.json, if it's there; nothing else.

    Raises:
        OSError: It couldn't be deleted.
    """
    (state_dir / ARRIVING_FILE).unlink(missing_ok=True)


def _place(state_dir: Path, arriving_path: Path) -> None:
    """Write the codes and the relay file, then identity.json last."""
    try:
        arriving = json.loads(arriving_path.read_text(encoding="utf-8"))
        identity = arriving["identity"]
        public_key = identity["identity"]["public_key"]
        codes = [
            (_code_path(state_dir, c["room"], c["file"]), c["sealed"]) for c in arriving["codes"]
        ]
        relay = arriving["relay"]
    except (ValueError, KeyError, TypeError):
        raise keys.IdentityError(f"{arriving_path} is malformed.") from None
    if keys.has_identity(state_dir) and keys.public_keys(state_dir)[0] != public_key:
        raise keys.IdentityError("A different identity is already active here; it isn't replaced.")
    for path, sealed in codes:
        _write_durably(path, sealed)
    if relay is not None:
        from signal_rooms.member_relay.cert import CERT_FILE

        _write_durably(state_dir / CERT_FILE, relay)
    _write_durably(state_dir / keys.IDENTITY_FILE, identity)


def _tidy_moved(state_dir: Path, active_key: str) -> None:
    """Delete identity.moved.json of the active key; keep another key's under its own name."""
    moved = state_dir / MOVED_FILE
    if not moved.is_file():
        return
    try:
        key = json.loads(moved.read_text(encoding="utf-8"))["identity"]["public_key"]
    except (ValueError, KeyError, TypeError):
        key = None
    if key == active_key:
        moved.unlink()
        return
    if isinstance(key, str) and PUBLIC_KEY_PATTERN.fullmatch(key):
        kept = state_dir / f"identity.moved-{key[:8]}.json"
    else:
        kept = _unused_unreadable(state_dir)
    replace_file(moved, kept)


def _unused_unreadable(state_dir: Path) -> Path:
    """A name for an unreadable moved identity that doesn't overwrite an earlier one."""
    kept, number = state_dir / "identity.moved-unreadable.json", 1
    while kept.exists():
        number += 1
        kept = state_dir / f"identity.moved-unreadable-{number}.json"
    return kept


def _code_files(state_dir: Path) -> list[Path]:
    from signal_rooms.membership.recovery_file import CODE_DIR

    return sorted(state_dir.glob(f"rooms/*/{CODE_DIR}/*.json"))


def _open_code(path: Path) -> dict[str, str]:
    from signal_rooms.membership.recovery_file import unseal_code

    # `receive` would refuse the name without saying which file it was.
    if not CODE_FILE_PATTERN.fullmatch(path.name):
        raise keys.IdentityError(f"{path} isn't a recovery code file; move it away, then rerun.")
    try:
        key = json.loads(path.read_text(encoding="utf-8"))["key"]
        code = unseal_code(path)
    except (OSError, ValueError, KeyError, TypeError, SecretStoreError) as error:
        raise _cannot_open(path, error) from None
    return {
        "room": path.parent.parent.name,
        "file": path.name,
        "key": key,
        "secret": _text(code.encode()),
    }


def _open_relay(state_dir: Path) -> dict[str, Any] | None:
    from signal_rooms.member_relay import MemberRelayError, load_or_create_cert
    from signal_rooms.member_relay.cert import CERT_FILE

    path = state_dir / CERT_FILE
    if not path.is_file():  # load_or_create_cert would make one
        return None
    try:
        key = load_or_create_cert(state_dir).key_der
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, MemberRelayError) as error:
        raise _cannot_open(path, error) from None
    del data["secret_blob"]
    return {**data, "secret": _text(key)}


def _reseal_key(sent: dict[str, Any], entropy: bytes) -> dict[str, Any]:
    """One identity.json key record from a sent one, its seed checked and sealed for this PC."""
    seed = base64.b64decode(sent["secret"], validate=True)
    if keys._public_hex(Ed25519PrivateKey.from_private_bytes(seed)) != sent["public_key"]:
        raise keys.IdentityError("A sent key doesn't match its public key.")
    record = {name: sent[name] for name in ("alg", "v", "public_key", "created")}
    record["secret_blob"] = _text(protect(seed, entropy))
    keys._record(record, "sent")  # alg, version and field types
    return record


def _reseal_code(state_dir: Path, sent: dict[str, str]) -> dict[str, Any]:
    from signal_rooms.membership.recovery_file import ENTROPY_BYTES

    _code_path(state_dir, sent["room"], sent["file"])  # the names become a path: check them
    entropy = os.urandom(ENTROPY_BYTES)
    sealed = {
        "v": 1,
        "key": sent["key"],
        "entropy": _text(entropy),
        "blob": _text(protect(base64.b64decode(sent["secret"], validate=True), entropy)),
    }
    return {"room": sent["room"], "file": sent["file"], "sealed": sealed}


def _reseal_relay(sent: dict[str, Any]) -> dict[str, Any]:
    from signal_rooms.member_relay.cert import ENTROPY

    data = dict(sent)
    key = base64.b64decode(data.pop("secret"), validate=True)
    return {**data, "secret_blob": _text(protect(key, ENTROPY))}


def _code_path(state_dir: Path, room_id: str, name: str) -> Path:
    """Where a code goes. ValueError for a room id or file name that could leave the folder."""
    from signal_rooms.membership.recovery_file import CODE_DIR

    if not CODE_FILE_PATTERN.fullmatch(name):
        raise ValueError("not a recovery code file name")
    return room_state_dir(state_dir, room_id) / CODE_DIR / name


def _text(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _cannot_open(path: Path, error: Exception) -> keys.IdentityError:
    """Names the file and the kind of failure, never what the file or the error holds."""
    return keys.IdentityError(f"Can't open {path} ({type(error).__name__}); nothing was sent.")


def _write_durably(path: Path, data: dict[str, Any]) -> None:
    """Owner-only JSON that is on disk when this returns, and never half there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temp = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as file:
            restrict_to_owner(temp)  # before the data goes in
            file.write(json.dumps(data, indent=2))
            file.flush()
            os.fsync(file.fileno())
        replace_file(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    if os.name != "nt":  # the rename itself; Windows has no folder handle to flush
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
