"""kit/paths.py: venv layout per OS."""

from pathlib import Path

import pytest

from analysis_chamber.kit import paths


@pytest.mark.parametrize(
    ("platform", "python", "site_packages"),
    [
        ("win32", ("Scripts", "python.exe"), ("Lib", "site-packages")),
        ("linux", ("bin", "python"), ("lib", "python3.12", "site-packages")),
    ],
)
def test_venv_layout(monkeypatch, platform, python, site_packages) -> None:
    monkeypatch.setattr(paths.sys, "platform", platform)
    venv = Path("v")
    assert paths.venv_python(venv) == venv.joinpath(*python)
    assert paths.venv_site_packages(venv) == venv.joinpath(*site_packages)
