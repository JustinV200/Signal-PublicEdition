"""Well-known filesystem locations for KeyForge.

Paths come from this file's place in the source tree
(tools/keyforge/src/keyforge/config/paths.py), which holds because uv installs the
project in editable mode.
"""

from pathlib import Path

# parents: [0] config, [1] keyforge, [2] src, [3] tools/keyforge
TOOL_ROOT: Path = Path(__file__).resolve().parents[3]

# The per-machine settings (gitignored); keyforge.example.toml is the template.
CONFIG_FILE: Path = TOOL_ROOT / ".state" / "keyforge.toml"

# Where `keyforge synth` and the Download CSV dialog put CSVs by default. Gitignored.
OUTPUT_DIR: Path = TOOL_ROOT / "output"
