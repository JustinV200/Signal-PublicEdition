"""`fleet devices`: the JSON line the console reads, and what it never prints."""

import json

import pytest

from signal_fleet.cli.main import run
from signal_fleet.errors import FleetError, Refused
from signal_fleet.link import Device
from signal_fleet.link.tailscale import SIGNED_OUT


class Net:
    def __init__(self, error=None):
        self.error = error

    def my_devices(self):
        if self.error:
            raise self.error
        return [
            Device("desk-pc", "windows", True, None, True, False),
            Device("pixel", "android", False, "2026-12-18T10:00:00Z", False, True),
        ]


def no_context():
    pytest.fail("devices needs no checkout or move state")


def test_json_is_the_last_line_with_only_public_fields(capsys):
    assert run(["devices", "--json"], no_context, lambda: Net()) == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert json.loads(last) == {
        "devices": [
            {
                "name": "desk-pc",
                "os": "windows",
                "online": True,
                "last_seen": None,
                "this_pc": True,
                "phone": False,
            },  # fmt: skip
            {
                "name": "pixel",
                "os": "android",
                "online": False,
                "last_seen": "2026-12-18T10:00:00Z",
                "this_pc": False,
                "phone": True,
            },  # fmt: skip
        ]
    }


@pytest.mark.parametrize(
    ("error", "word"),
    [
        (SIGNED_OUT, "signed out"),
        (FleetError("`tailscale status` failed: node key abc123"), "couldn't be read"),
        (Refused("host desk.secret.ts.net refused"), "couldn't be read"),
    ],
)
def test_a_problem_prints_fixed_words_and_a_fix_and_exits_1(capsys, error, word):
    assert run(["devices", "--json"], no_context, lambda: Net(error)) == 1
    out = capsys.readouterr().out
    said = json.loads(out.strip().splitlines()[-1])
    assert set(said) == {"words", "fix"} and word in said["words"]
    assert "abc123" not in out and "secret" not in out


def test_without_json_it_is_a_plain_list(capsys):
    assert run(["devices"], no_context, lambda: Net()) == 0
    out = capsys.readouterr().out
    assert "desk-pc (this PC)" in out and "offline, last seen 2026-12-18" in out
