"""`python -m trading_desk`: the CLI, for the scheduled daemon task (pythonw has no shim)."""

import sys

from trading_desk.cli import main

sys.exit(main())
