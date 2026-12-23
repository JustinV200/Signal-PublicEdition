"""The docker check: Linux also needs the buildx plugin."""

import shutil

import pytest

from signal_setup import platforms, prereqs


@pytest.mark.parametrize(
    ("platform", "has_buildx", "is_present"),
    [
        (platforms.LINUX, False, False),
        (platforms.LINUX, True, True),
        (platforms.WINDOWS, False, True),
    ],
    ids=["linux-without-buildx", "linux-with-buildx", "windows"],
)
def test_docker_needs_buildx_on_linux(tmp_path, monkeypatch, platform, has_buildx, is_present):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(platforms, "current", lambda: platform)
    monkeypatch.setattr(prereqs, "BUILDX_DIRS", (str(tmp_path),))
    monkeypatch.setattr(prereqs.Path, "home", lambda: tmp_path / "home")
    if has_buildx:
        (tmp_path / "docker-buildx").write_text("")

    assert prereqs.PREREQS["docker"].is_present() is is_present
