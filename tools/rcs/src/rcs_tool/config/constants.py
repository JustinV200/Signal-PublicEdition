"""Values several rcs packages need: the no-console flag for child processes, the log format."""

import os

# No console window for child processes on Windows (subprocess.CREATE_NO_WINDOW).
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
