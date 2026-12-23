"""is_test_signing_on: the one switch that lets the CLI token use console-only routes in tests.

Needs the env var, a marker file in the state dir, and a state dir that isn't the real
`tools/rooms/.state`. main.py evaluates it once at start.
"""

import os
from pathlib import Path

from signal_rooms import paths

TEST_SIGNING_ENV = "SIGNAL_ROOMS_TEST_SIGNING"
TEST_SIGNING_MARKER = "test-signing"


def is_test_signing_on(state_dir: Path) -> bool:
    """True only with env == "1", the marker file in `state_dir`, and a non-default state dir."""
    return (
        os.environ.get(TEST_SIGNING_ENV) == "1"
        and (state_dir / TEST_SIGNING_MARKER).is_file()
        and not _is_real_state_dir(state_dir)
    )


def _is_real_state_dir(state_dir: Path) -> bool:
    """True if `state_dir` is the real state folder by any spelling (by file identity).

    resolve() keeps Windows long-path and network-share prefixes and junction names, so two
    paths can differ as text while being the same folder.
    """
    real = paths.DEFAULT_STATE_DIR
    return real.exists() and os.path.samefile(state_dir, real)
