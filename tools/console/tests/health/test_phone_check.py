"""The doctor's Phone access row: off, ON for the host with the phone count, or a bad file."""

import pytest
from conftest import tmp_health_paths

from signal_console.health.phone_check import phone_row
from signal_console.paths import PHONE_DEVICES_FILE
from signal_console.phone import PhoneDevices, RemoteConfig, save_remote_config

HOST = "pc.tail1234.ts.net"


@pytest.mark.parametrize(
    ("setup", "level", "words"),
    [
        ("none", "ok", "Phone access is off."),
        ("on", "ok", f"Phone access is ON for {HOST} · 1 phone paired."),
        ("invalid", "attention", "Phone access is shut because remote.json isn't JSON."),
        (
            "not utf-8",
            "attention",
            "Phone access is shut because remote.json can't be read (UnicodeDecodeError).",
        ),
        (
            "devices file",
            "attention",
            f"Phone access is ON for {HOST}, but the paired phones' file can't be read"
            " (JSONDecodeError).",
        ),
    ],
)
def test_phone_row(tmp_path, setup, level, words):
    if setup in ("on", "devices file"):
        save_remote_config(tmp_path / "remote.json", RemoteConfig(HOST, "me@example.com"))
        devices = PhoneDevices(tmp_path / PHONE_DEVICES_FILE)
        devices.pair(devices.issue_pair_key("Pixel"))
    if setup == "devices file":
        (tmp_path / PHONE_DEVICES_FILE).write_text("{", encoding="utf-8")
    elif setup == "not utf-8":
        (tmp_path / "remote.json").write_bytes(b"\xff\xfe{")
    elif setup == "invalid":
        (tmp_path / "remote.json").write_text("{", encoding="utf-8")
    row = phone_row(tmp_health_paths(tmp_path))
    assert (row.name, row.level, row.words) == ("Phone access", level, words)
