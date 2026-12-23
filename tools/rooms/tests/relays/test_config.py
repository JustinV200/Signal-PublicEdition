"""Relay list validation (same rules as the sidecar's /v1/start) and the default."""

import pytest

from signal_rooms.relays import RelayConfig, RelayConfigError, load_relays, validate_relays

GOOD = "https://relay.example.com"


@pytest.mark.parametrize(
    ("mode", "urls"),
    [
        ("public", [GOOD]),
        ("custom", []),
        ("custom", ["http://relay.example.com"]),
        ("custom", ["https://user:pw@relay.example.com"]),
        ("custom", [GOOD] * 9),
        ("custom", ["https://" + "a" * 250 + ".com"]),
        ("fastest", [GOOD]),
    ],
)
def test_invalid_relays_are_refused(mode, urls):
    with pytest.raises(RelayConfigError):
        validate_relays(mode, urls)


@pytest.mark.parametrize("mode", ["custom", "public_then_custom"])
def test_good_relays(mode):
    assert validate_relays(mode, [GOOD]) == RelayConfig(mode, (GOOD,))


def test_missing_file_is_the_public_default(tmp_path):
    assert load_relays(tmp_path) == RelayConfig("public", ())
