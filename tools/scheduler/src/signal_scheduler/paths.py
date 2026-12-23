"""Where the scheduler keeps its files (the tool folder, its config, its .state folder) and
where the repo root is."""

from pathlib import Path

# src/signal_scheduler/paths.py -> tools/scheduler
TOOL_DIR = Path(__file__).resolve().parents[2]
# tools/scheduler -> the repo root, where the other tools live (reached by their CLIs).
REPO_ROOT = TOOL_DIR.parents[1]
STATE_DIR = TOOL_DIR / ".state"
CONFIG_FILE = TOOL_DIR / "config.toml"
EXAMPLE_CONFIG_FILE = TOOL_DIR / "config.example.toml"
