"""`python -m jobhunt_tool`: runs the same CLI as the `jobhunt` console script."""

import sys

from jobhunt_tool.cli.main import main

sys.exit(main())
