"""Installs one Linux unit or launcher from data/tools.json (`units`, `launchers`).

Run by a tool's `linux_argv` step as
`python -m signal_setup.autostart.install_unit <id> [port]`, from the repo root. A unit
becomes files under ~/.config/systemd/user/ and is enabled (not started) under
signal.target; a launcher becomes a .desktop file in ~/.local/share/applications/.
Windows never reaches this: its steps run PowerShell scripts.
"""

import shutil
import sys
from pathlib import Path

from signal_setup import registry
from signal_setup.autostart.backends import SystemdScheduler, UnitSpec, render_desktop
from signal_setup.progress import DEFAULT_PORT
from signal_setup.registry import Unit

# tools/setup/src/signal_setup/autostart/install_unit.py -> the repo root is five folders up.
REPO_ROOT = Path(__file__).resolve().parents[5]
APPLICATIONS_DIR = Path.home() / ".local" / "share" / "applications"


def _argv(unit: Unit, port: str) -> tuple[str, ...]:
    """The unit's command with {port} filled and argv[0] made absolute.

    A user unit's PATH lacks ~/.local/bin, where uv lives, so the program is looked up
    here. Raises RuntimeError when it isn't installed.
    """
    program = shutil.which(unit.argv[0])
    if program is None:
        raise RuntimeError(f"{unit.argv[0]} isn't installed or isn't on PATH")
    return (program, *(a.replace("{port}", port) for a in unit.argv[1:]))


def install_unit(unit: Unit, port: str, scheduler: SystemdScheduler, root: Path = REPO_ROOT) -> str:
    """Write, load and enable `unit` under signal.target (not started).

    Returns the linger note ("" when lingering is on). Raises RuntimeError / OSError.
    """
    spec = UnitSpec(
        unit.name,
        unit.description.replace("{port}", port),
        _argv(unit, port),
        working_dir=str(root),
        interval=unit.interval,
        calendar=unit.calendar,
    )
    note = scheduler.install(spec)
    scheduler.enable(unit.enabled_name(port))
    return note


def install_launcher(
    launcher: Unit, port: str, apps_dir: Path = APPLICATIONS_DIR, root: Path = REPO_ROOT
) -> Path:
    """Write the .desktop launcher into `apps_dir` (it starts in the repo root, where its
    relative --project resolves); returns its path."""
    text = render_desktop(
        launcher.name, _argv(launcher, port), launcher.description, working_dir=str(root)
    )
    apps_dir.mkdir(parents=True, exist_ok=True)
    path = apps_dir / f"signal-{launcher.id}.desktop"
    path.write_text(text, encoding="utf-8")
    return path


def main(argv: list[str]) -> int:
    """`install_unit <id> [port]`: exit 0 when installed, 1 (message on stderr) when not."""
    if not argv:
        print("usage: install_unit <unit or launcher id> [port]", file=sys.stderr)
        return 2
    port = argv[1] if len(argv) > 1 else str(DEFAULT_PORT)
    launchers = {u.id: u for u in registry.units("launchers")}
    units = {u.id: u for u in registry.units()}
    try:
        if argv[0] in launchers:
            print(f"Wrote {install_launcher(launchers[argv[0]], port)}")
        elif argv[0] in units:
            note = install_unit(units[argv[0]], port, SystemdScheduler())
            print(
                f"Installed {units[argv[0]].name} under signal.target."
                + (f" {note}" if note else "")
            )
        else:
            raise RuntimeError(f"no unit or launcher {argv[0]!r}")
    except (RuntimeError, OSError, ValueError) as error:
        print(f"install_unit: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
