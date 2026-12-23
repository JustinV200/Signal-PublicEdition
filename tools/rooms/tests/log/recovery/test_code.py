"""The recovery code: typed forms give the same key, bad text is refused."""

import pytest

from signal_rooms.log.recovery import (
    RecoveryCodeError,
    derive_recovery_key,
    new_recovery,
    recovery_commit,
)


def test_code_round_trip():
    fresh = new_recovery()
    typed = [
        fresh.code,
        fresh.code.lower(),
        fresh.code.replace("-", " "),
        fresh.code.translate(str.maketrans("OIB", "018")),
    ]
    for text in typed:
        assert recovery_commit(derive_recovery_key(text)) == fresh.commit
    assert recovery_commit(derive_recovery_key(new_recovery().code)) != fresh.commit


@pytest.mark.parametrize("text", ["A" * 23, "A" * 25, "A" * 23 + "!", ""])
def test_bad_code_refused(text):
    with pytest.raises(RecoveryCodeError):
        derive_recovery_key(text)
