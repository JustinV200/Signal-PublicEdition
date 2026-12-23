"""verify_engine: refuse to run a gmcli whose SHA-256 isn't the pinned one.

This catches drift (an accidental rebuild or upgrade, a partial copy) and keeps
the version that was tested. It isn't a defence against an attacker: anything
running as the owner could change rcs.toml too.
"""

import hashlib
from pathlib import Path

from rcs_tool.engine.errors import EngineError, EngineErrorKind

_CHUNK_BYTES = 1 << 20


def verify_engine(path: Path, expected_sha256: str) -> None:
    """Check the engine file against its expected hash.

    Args:
        path: The file named last in the engine command.
        expected_sha256: Lowercase hex SHA-256 from rcs.toml.

    Raises:
        EngineError: MISSING if it can't be read, HASH_MISMATCH if the hash differs.
    """
    digest = hashlib.sha256()
    try:
        with path.open("rb") as engine_file:
            while chunk := engine_file.read(_CHUNK_BYTES):
                digest.update(chunk)
    except OSError:
        raise EngineError(EngineErrorKind.MISSING) from None
    if digest.hexdigest() != expected_sha256:
        raise EngineError(EngineErrorKind.HASH_MISMATCH)
