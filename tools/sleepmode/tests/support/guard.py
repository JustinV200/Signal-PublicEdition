"""No test may reach the real PC: the stubs conftest.py puts over every real exit.

Each patches the lowest call, not a class or a name another module imported, because
default arguments and `from x import y` keep the original. There is no switch to turn
it off: a test that needs one of these patches its own fake on top.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from sleepmode import cli, wiring
from sleepmode.lighting import openrgb_server
from sleepmode.screens import ddc

LUA = shutil.which("lua")  # what hyprland/test_guard_lua.py runs


class RealPcTouched(BaseException):
    """A test reached the real PC. Not an Exception, so no `except Exception` hides it."""


def block_real_pc(monkeypatch, tmp_path: Path) -> list[str]:
    """Patch every way out to the real PC.

    Returns:
        What was reached, appended to by each stub: a worker thread's exception doesn't
        fail a test, so the fixture asserts this is empty at the end.
    """
    touched: list[str] = []

    def block(module: object, name: str) -> None:
        def blocked(*_args: object, **_kwargs: object) -> None:
            _refuse(touched, f"{module.__name__}.{name}")

        monkeypatch.setattr(module, name, blocked)

    if sys.platform == "win32":
        from sleepmode.keeper import awake, blackout, input_hooks

        block(blackout, "_user32")
        block(input_hooks, "_user32")
        block(ddc, "_dxva2")
        block(awake, "_set_state")
    block(openrgb_server, "_try_connect")
    block(wiring, "SleepDeps")
    block(wiring, "NightViewClient")
    monkeypatch.setattr(wiring, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(cli, "_configure_logging", lambda: None)
    monkeypatch.setattr(subprocess, "Popen", _guarded_popen(touched))
    return touched


def _refuse(touched: list[str], what: str) -> None:
    touched.append(what)
    raise RealPcTouched(what)


def _guarded_popen(touched: list[str]) -> type:
    """subprocess.Popen (so subprocess.run too) for `python -c` and the tests' lua only."""

    class GuardedPopen(subprocess.Popen):
        def __init__(self, args, *rest, **options) -> None:
            argv = [args] if isinstance(args, str | bytes | Path) else list(args)
            is_python_code = argv[:2] == [sys.executable, "-c"]
            if not (is_python_code or (LUA is not None and argv[0] == LUA)):
                _refuse(touched, f"a process: {argv}")
            super().__init__(args, *rest, **options)

    return GuardedPopen
