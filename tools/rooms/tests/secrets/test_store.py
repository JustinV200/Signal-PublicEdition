"""The secret store: a round trip on this OS, and that another tool's entropy can't open it."""

import pytest

from signal_rooms.secrets import SecretStoreError, protect, unprotect


def test_round_trip_and_wrong_entropy_fails():
    blob = protect(b"seed-bytes", b"entropy-a")
    assert blob != b"seed-bytes"
    assert unprotect(blob, b"entropy-a") == b"seed-bytes"
    with pytest.raises(SecretStoreError):
        unprotect(blob, b"entropy-b")
