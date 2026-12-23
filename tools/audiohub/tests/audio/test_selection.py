"""Tests for audiohub.audio.selection: auto, named and fallback device choice (devices faked)."""

import pytest

from audiohub.audio import DeviceInfo, devices, select_device, selection

# Each case is a run of steps: (headsets connected now, spec, expected input device name).
# Order within a step is the PortAudio index order, so a reconnect can renumber.
CASES = {
    "auto, no headset: system default": [((), "auto", None)],
    "auto, one headset": [(("A",), "auto", "Headset (A)")],
    "named device present wins over the headset": [(("A",), "usb", "Microphone (USB)")],
    "named device missing falls back to the headset": [(("A",), "nope", "Headset (A)")],
    "named device missing, no headset: system default": [((), "nope", None)],
    "newest headset wins, then the older one when it leaves": [
        (("A",), "auto", "Headset (A)"),
        (("A", "B"), "auto", "Headset (B)"),
        (("A",), "auto", "Headset (A)"),
    ],
    "stereo output beats the Hands-Free one": [(("HF",), "auto", "Headset (HF)")],
    "disconnect falls back, reconnect (renumbered) returns": [
        (("A",), "auto", "Headset (A)"),
        ((), "auto", None),
        (("X", "A"), "auto", "Headset (A)"),
    ],
}


def _fake_devices(headsets: tuple[str, ...]) -> list[DeviceInfo]:
    rows = [("Microphone (USB)", 1, 0), ("Speakers (USB)", 0, 2)]
    for name in headsets:
        # A headset with a Hands-Free output listed first and the stereo one after it.
        if name == "HF":
            rows.append((f"Headset ({name} Hands-Free)", 0, 1))
        rows += [(f"Headset ({name})", 1, 0), (f"Headphones ({name})", 0, 2)]
    return [
        DeviceInfo(i, n, "Windows WASAPI", ins, outs, 48000.0, i < 2, i < 2)
        for i, (n, ins, outs) in enumerate(rows)
    ]


@pytest.mark.parametrize("steps", CASES.values(), ids=CASES.keys())
def test_device_selection(steps, monkeypatch):
    monkeypatch.setattr(selection, "_arrival_order", [])
    for headsets, spec, expected in steps:
        present = _fake_devices(headsets)
        monkeypatch.setattr(selection, "list_devices", lambda present=present: present)
        monkeypatch.setattr(devices, "list_devices", lambda present=present: present)
        index = select_device(spec, "input")
        assert (None if index is None else present[index].name) == expected
        output = select_device(spec, "output")
        if expected and "Headset" in expected:  # the same headset serves output
            assert present[output].name == expected.replace("Headset", "Headphones")


def test_missing_named_device_logs_the_fallback(monkeypatch, caplog):
    monkeypatch.setattr(selection, "_arrival_order", [])
    present = _fake_devices(())
    monkeypatch.setattr(selection, "list_devices", lambda: present)
    monkeypatch.setattr(devices, "list_devices", lambda: present)
    assert select_device("nope", "output") is None
    assert "using the system default" in caplog.text
