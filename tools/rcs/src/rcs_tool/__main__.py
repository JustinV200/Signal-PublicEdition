"""`python -m rcs_tool`: the rcs CLI, for the scheduled daemon task (pythonw has no script shim)."""

import sys

from rcs_tool.cli import main

sys.exit(main())
