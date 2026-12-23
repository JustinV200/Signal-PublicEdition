"""Where the daemon reads the model ceiling: its own module, so rules and role_models share it."""

from pathlib import Path

from claude_sessions.models.model_ceiling import ceiling_file_for

CEILING_FILE = ceiling_file_for(Path(__file__))
