"""`console phone`: enable/disable write the file offline, pair prints a scriptable link,
and revoke works with the server down."""

import pytest

from signal_console.cli import main, phone_command
from signal_console.paths import PHONE_DEVICES_FILE, REMOTE_CONFIG_FILE
from signal_console.phone import PhoneDevices

HOST = "pc.tail1234.ts.net"


@pytest.fixture
def state_dir(tmp_path, monkeypatch):
    # Never the real .state; no daemon.json there, so no server counts as running.
    monkeypatch.setattr(phone_command, "STATE_DIR", tmp_path)
    return tmp_path


def test_enable_status_disable_offline(state_dir, capsys):
    assert main(["phone", "enable", "--host", HOST.upper(), "--login", "me@x.com"]) == 0
    enabled = capsys.readouterr().out
    assert main(["phone", "status"]) == 0
    status = capsys.readouterr().out
    assert main(["phone", "disable"]) == 0

    assert "tailscale serve --bg --https=8443 http://127.0.0.1:8791" in enabled
    assert "takes effect when it starts" in enabled
    assert status == f"Phone access: ON for {HOST} · 0 phones paired\n"
    assert not (state_dir / REMOTE_CONFIG_FILE).exists()
    # A bad host never writes the file.
    assert main(["phone", "enable", "--host", "pc.example.com", "--login", "me"]) == 1
    assert not (state_dir / REMOTE_CONFIG_FILE).exists()


def test_pair_link_only_prints_just_the_link(state_dir, capsys, monkeypatch):
    link = f"https://{HOST}:8443/#pair=abc"
    asked = []

    def fake_post(state, path, body, timeout_s):
        asked.append(body)
        return {"link": link}

    monkeypatch.setattr(phone_command, "post_local", fake_post)
    assert main(["phone", "pair", "--label", "Pixel", "--link-only"]) == 0
    assert capsys.readouterr().out == f"{link}\n"
    assert asked == [{"op": "pair", "label": "Pixel"}]


def test_revoke_with_the_server_down_edits_the_files(state_dir, capsys):
    devices = PhoneDevices(state_dir / PHONE_DEVICES_FILE)
    devices.pair(devices.issue_pair_key("Pixel"))

    assert main(["phone", "revoke", "pixel"]) == 0
    assert devices.devices() == []
    assert 'Unpaired "Pixel".' in capsys.readouterr().out
