"""The vault's Linux hints: named when the keyring programs are missing, never on Windows."""

import pytest

from signal_setup import platforms, prereqs, registry


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        (platforms.LINUX, ["pacman -S --needed libsecret", "pacman -S --needed gnome-keyring"]),
        (platforms.WINDOWS, []),
    ],
)
def test_a_missing_keyring_is_pointed_out_on_linux_only(monkeypatch, platform, expected):
    monkeypatch.setattr(platforms, "current", lambda: platform)
    monkeypatch.setattr(prereqs.shutil, "which", lambda name: None if name != "uv" else name)

    lacking = prereqs.missing(registry.by_id("vault").prereqs)

    assert [p.how_to_get().split("sudo ")[1] for p in lacking] == expected
