"""The one error the cookie file's sealing raises, whatever the platform."""


class SealError(Exception):
    """The blob couldn't be sealed or unsealed (wrong user or key, corrupt, wrong entropy)."""
