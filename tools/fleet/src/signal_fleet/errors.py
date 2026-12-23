"""Fleet's errors. Every message is words for the owner and never holds a secret."""


class FleetError(Exception):
    """Base of every error fleet raises on purpose."""


class Refused(FleetError):
    """The command won't run as asked: wrong PC, wrong phase or a check that failed."""


class LinkLost(FleetError):
    """The other PC stopped answering. Running the command again goes on."""


class PeerRefused(FleetError):
    """The other PC (or whatever answered for it) said no."""


class OutOfSpace(FleetError):
    """A disk is too full."""


class StillRunning(FleetError):
    """Something of Signal's is still running; the message names it."""
