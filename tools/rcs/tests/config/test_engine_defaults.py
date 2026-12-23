"""With no engine lines in rcs.toml, load_config runs this platform's pinned gmcli."""

import os
import shutil
from pathlib import Path

import pytest

from rcs_tool.config import PINNED_GMCLI_SHA256, TOOL_ROOT, load_config

BINARY = "gmcli.exe" if os.name == "nt" else "gmcli"


@pytest.mark.parametrize("copy_example", [False, True], ids=["no-file", "example-copied"])
def test_engine_defaults_to_the_platforms_pin(tmp_path: Path, copy_example: bool) -> None:
    config_file = tmp_path / "rcs.toml"
    if copy_example:
        shutil.copyfile(TOOL_ROOT / "rcs.example.toml", config_file)
    engine = load_config(config_file, tool_root=tmp_path).engine
    assert engine.sha256 == PINNED_GMCLI_SHA256
    assert engine.command == (str(tmp_path / ".state" / "bin" / BINARY),)
