"""What `setup sync` can sync: every tool project, plus the packages run as their own project.

The other `packages/` are editable installs inside each tool's venv, so syncing the tool
covers them. `mcpshim` is the shim launch (`uv run --project packages/mcpshim`) and `confirm`
is the dialog child, so each has a venv of its own.
"""

from pathlib import Path

# Packages that have their own venv; the rest live inside the tools' venvs.
OWN_VENV_PACKAGES = ("mcpshim", "confirm")
# Setup can't replace the exe it's running from.
SETUP_NAME = "setup"
SKIP_SETUP_LINE = (
    "setup: skipped, syncing it would replace the exe setup is running from. "
    "After setup exits, run `uv sync --project tools/setup --frozen`."
)


def targets(root: Path) -> dict[str, Path]:
    """Sync name -> project folder: each tools/<name> with a pyproject.toml, then the packages."""
    found = {
        folder.name: folder
        for folder in sorted((root / "tools").iterdir())
        if (folder / "pyproject.toml").is_file()
    }
    for name in OWN_VENV_PACKAGES:
        found[name] = root / "packages" / name
    return found
