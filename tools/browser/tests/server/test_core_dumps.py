"""A process that runs vault fills must not dump core on Linux: the server and visit mode."""

import subprocess
import sys

import pytest

# Runs the entry point itself (neither call launches a browser), in a process of
# its own because the limit can't be raised again.
CODE = """
import resource, sys
from {module} import main
try:
    main(sys.argv[1:])
except SystemExit:
    pass
print(resource.getrlimit(resource.RLIMIT_CORE))
"""
# Each with a config that doesn't exist, so it stops right after loading.
ENTRY_POINTS = {
    "server": ("browser_tool.server.main", ["--check", "--config", "missing.toml"]),
    "visit": (
        "browser_tool.visit.cli",
        ["--config", "missing.toml", "--plan", "plan.json", "--out", "out.json"],
    ),
}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX core limits")
@pytest.mark.parametrize(("module", "args"), ENTRY_POINTS.values(), ids=ENTRY_POINTS.keys())
def test_core_dumps_are_turned_off(tmp_path, module, args):
    completed = subprocess.run(
        [sys.executable, "-c", CODE.format(module=module), *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert completed.stdout.splitlines()[-1] == "(0, 0)"
