"""Where the tool, its config and its gitignored state live on disk.

Derived from this file's location: the project is installed editable, so
__file__ is inside tools/trading-desk/src/trading_desk/config/.
"""

from pathlib import Path

# config/ -> trading_desk/ -> src/ -> trading-desk/
TOOL_DIR = Path(__file__).resolve().parents[3]
# trading-desk/ -> tools/ -> the Signal repo
REPO_ROOT = TOOL_DIR.parents[1]
DEFAULT_CONFIG_PATH = TOOL_DIR / "config.toml"
EXAMPLE_CONFIG_PATH = TOOL_DIR / "config.example.toml"
# Everything the tool writes at runtime lives here (gitignored, spec section 9).
STATE_DIR = TOOL_DIR / ".state"
DB_PATH = STATE_DIR / "desk.db"
BACKUPS_DIR = STATE_DIR / "backups"
LOGS_DIR = STATE_DIR / "logs"
PLANS_DIR = STATE_DIR / "plans"
