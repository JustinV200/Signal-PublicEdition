"""SnapshotError: why a WIP snapshot couldn't be built, in words."""


class SnapshotError(RuntimeError):
    """The snapshot failed (git trouble, no remote main, unsafe path, bad fingerprint...)."""
