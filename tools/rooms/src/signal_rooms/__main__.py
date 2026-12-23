"""`python -m signal_rooms ...`: the same CLI as the `rooms` script (autostart uses it)."""

import sys

from signal_rooms.cli import main

sys.exit(main())
