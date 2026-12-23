"""The stored switches."""

from signal_rooms.presence.settings import PresenceSettings, load_settings, save_settings


def test_damaged_settings_mean_off(tmp_path):
    assert load_settings(tmp_path) == PresenceSettings(True, True)
    save_settings(tmp_path, PresenceSettings(False, True))
    assert load_settings(tmp_path) == PresenceSettings(False, True)
    (tmp_path / "presence_settings.json").write_text('{"v":1,"typing":1}', encoding="utf-8")
    assert load_settings(tmp_path) == PresenceSettings(False, False)
