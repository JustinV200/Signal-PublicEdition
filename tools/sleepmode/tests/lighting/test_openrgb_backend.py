"""Tests for the OpenRGB backend's snapshot and restore rules, on a fake SDK server."""

from pathlib import Path

import pytest
from support.openrgb_fakes import FakeProfile, make_server

from sleepmode.config import DAY_PROFILE, SNAPSHOT_PROFILE
from sleepmode.lighting import Lighting

pytestmark = pytest.mark.usefixtures("windows_lighting")


def test_one_snapshot_per_sleep_and_wake_prefers_the_day_profile(tmp_path: Path) -> None:
    server = make_server()
    lighting = Lighting(tmp_path / "sleepmode.toml", open_session=server.opener())

    first = lighting.off(may_snapshot=True)
    assert server.saved == [SNAPSHOT_PROFILE]
    assert all(device.is_dark for device in server.devices)
    assert any(f"no `{DAY_PROFILE}` profile" in note for note in first.notes)

    # A sleep that replaces this one mustn't save over the snapshot, even when a light
    # came back on in between; nor may a new sleep that finds the lights already off.
    server.devices[0].light_up()
    lighting.off(may_snapshot=False)
    lighting.off(may_snapshot=True)
    assert server.saved == [SNAPSHOT_PROFILE]

    lighting.restore()
    server.profiles.append(FakeProfile(DAY_PROFILE))
    lighting.restore()
    assert server.loaded == [SNAPSHOT_PROFILE, DAY_PROFILE]

    # With a day profile, wake never loads the snapshot, so sleep doesn't save one.
    for device in server.devices:
        device.light_up()
    assert lighting.off(may_snapshot=True).notes == ()
    assert server.saved == [SNAPSHOT_PROFILE]
    # Every session is closed, and the snapshot's CLI save closed one more connection.
    assert server.disconnects == 7


def test_with_no_snapshot_yet_even_a_second_sleep_takes_one(tmp_path: Path) -> None:
    server = make_server()
    lighting = Lighting(tmp_path / "sleepmode.toml", open_session=server.opener())
    lighting.off(may_snapshot=False)
    assert server.saved == [SNAPSHOT_PROFILE]


def test_a_restore_with_nothing_to_load_is_not_a_failure(tmp_path: Path) -> None:
    server = make_server()
    report = Lighting(tmp_path / "sleepmode.toml", open_session=server.opener()).restore()
    assert report.notes and not report.has_failed  # so the wake stops owing it
    assert server.loaded == []
