"""Tests for op discovery: op files in group packages are found, and broken layouts are refused."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

from claude_sessions.ipc.ops import OpRegistryError, discover_ops

_OP_FILE = (
    "from claude_sessions.ipc.ops import OpSpec\n"
    "async def handle(ctx, args):\n"
    "    return {name!r}\n"
    "OP = OpSpec({name!r}, (), handle)\n"
)


def _make_package(root: Path, files: dict[str, str]):
    """Write a package named after root's folder, with files at relative paths, and import it."""
    name = f"fake_ops_{root.name}"
    (root / name).mkdir()
    (root / name / "__init__.py").write_text("")
    for relative, text in files.items():
        path = root / name / relative
        path.parent.mkdir(exist_ok=True)
        (path.parent / "__init__.py").touch()
        path.write_text(text)
    return importlib.import_module(name)


@pytest.mark.asyncio
async def test_ops_in_group_packages_are_found(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(tmp_path))
    package = _make_package(
        tmp_path,
        {
            "alpha/hello.py": _OP_FILE.format(name="hello"),
            "beta/bye.py": _OP_FILE.format(name="bye"),
            "helpers.py": "",  # a plain module beside the groups is not an op
        },
    )

    ops = discover_ops(package)

    assert sorted(ops) == ["bye", "hello"]
    assert await ops["hello"].handler(None, {}) == "hello"


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (
            {
                "alpha/one.py": _OP_FILE.format(name="same"),
                "beta/two.py": _OP_FILE.format(name="same"),
            },
            "defined twice",
        ),
        ({"alpha/no_op.py": "VALUE = 1\n"}, "has no OP"),
    ],
    ids=["duplicate-name", "missing-op"],
)
def test_broken_op_layouts_are_refused(
    tmp_path: Path, monkeypatch, files: dict[str, str], message: str
) -> None:
    monkeypatch.syspath_prepend(str(tmp_path))
    package = _make_package(tmp_path, files)

    with pytest.raises(OpRegistryError, match=message):
        discover_ops(package)


def test_client_loads_registry_without_the_daemon() -> None:
    """Regression: an op importing the daemon at top level broke the CLI and MCP server.

    Runs in a fresh process because the test session has the daemon loaded already.
    """
    script = (
        "import sys; "
        "from claude_sessions.ipc.ops.registry import op_registry; "
        "op_registry(); "
        "loaded = [m for m in sys.modules if m.startswith('claude_sessions.daemon')]; "
        "assert not loaded, loaded"
    )
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
