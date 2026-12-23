"""The daemon harness's fixtures, for the ops that need a running daemon."""

from daemon.conftest import daemon, repo

__all__ = ["daemon", "repo"]
