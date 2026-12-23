"""Path helpers for the kit and run venvs (Windows `Scripts`/`Lib`, POSIX `bin`/`lib/pythonX.Y`)."""

from __future__ import annotations

import sys
from pathlib import Path

from analysis_chamber.config import ChamberConfig

REQUIREMENTS_DIR = Path(__file__).parent / "requirements"
KIT_REQUIREMENTS = REQUIREMENTS_DIR / "kit-requirements.txt"  # pinned freeze minus torch
KIT_TORCH = REQUIREMENTS_DIR / "kit-torch.txt"  # torch plus the CUDA index
CONSTRAINTS_NAME = "kit-constraints.txt"
STAMP_NAME = "kit-stamp.txt"
POSIX_PYTHON_DIR = "python3.12"  # the kit pins Python 3.12 (pyproject requires-python)


def venv_bin(venv: Path) -> Path:
    """The folder holding a venv's executables."""
    return venv / ("Scripts" if sys.platform == "win32" else "bin")


def venv_python(venv: Path) -> Path:
    """The interpreter inside a venv."""
    return venv_bin(venv) / ("python.exe" if sys.platform == "win32" else "python")


def venv_site_packages(venv: Path) -> Path:
    """A venv's site-packages directory."""
    if sys.platform == "win32":
        return venv / "Lib" / "site-packages"
    return venv / "lib" / POSIX_PYTHON_DIR / "site-packages"


def constraints_path(config: ChamberConfig) -> Path:
    """Where the kit's constraints file lives."""
    return config.kit_venv / CONSTRAINTS_NAME


def kit_site_packages(config: ChamberConfig) -> Path:
    """The kit's site-packages directory."""
    return venv_site_packages(config.kit_venv)


def cuda_index_url() -> str:
    """The CUDA torch index from kit-torch.txt's `--index-url` line (the one source of it)."""
    for line in KIT_TORCH.read_text(encoding="utf-8").splitlines():
        if line.startswith("--index-url"):
            return line.split(maxsplit=1)[1].strip()
    raise ValueError(f"no --index-url line in {KIT_TORCH}")
