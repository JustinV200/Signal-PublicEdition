"""`python -m signal_scheduler <command>`: the same as the `scheduler` command.

register.ps1 starts the daemon as `pythonw -m signal_scheduler daemon`, because the
console script isn't windowless.
"""

import sys

from signal_scheduler.cli import main

sys.exit(main())
