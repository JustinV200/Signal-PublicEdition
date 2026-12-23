"""Paired phones on disk: at most two, and a token unused for 30 days stops working."""

import pytest

from signal_console.phone import IDLE_EXPIRY_S, MAX_DEVICES, PhoneDevices, PhoneError


def test_at_most_two_phones_and_unique_labels(tmp_path):
    devices = PhoneDevices(tmp_path / "devices.json", lambda: 1_800_000_000.0)
    keys = [devices.issue_pair_key(f"Phone {n}") for n in range(MAX_DEVICES + 1)]
    for key in keys[1:]:
        assert devices.pair(key) is not None
    # All three keys were issued before any was used: the limit is checked again on use.
    assert devices.pair(keys[0]) is None
    with pytest.raises(PhoneError, match="revoke one first"):
        devices.issue_pair_key("Third")

    assert devices.revoke("Phone 1") == ["Phone 1"]
    with pytest.raises(PhoneError, match="paired already"):
        devices.issue_pair_key("PHONE 2")  # labels are unique case-insensitively
    # Two pending keys for one label: the second is refused when used.
    first, second = devices.issue_pair_key("Tab"), devices.issue_pair_key("tab")
    assert devices.pair(first) is not None
    assert devices.pair(second) is None


def test_token_unused_for_thirty_days_stops_working(tmp_path):
    now = [1_800_000_000.0]
    devices = PhoneDevices(tmp_path / "devices.json", lambda: now[0])
    token, _ = devices.pair(devices.issue_pair_key("Pixel"))

    now[0] += IDLE_EXPIRY_S - 1
    assert devices.use(token) is not None  # used: the 30 days start again
    now[0] += IDLE_EXPIRY_S - 1
    assert devices.use("not-a-token") is None
    assert devices.use(token) is not None
    now[0] += IDLE_EXPIRY_S + 1
    assert devices.use(token) is None
    assert devices.devices() == []
