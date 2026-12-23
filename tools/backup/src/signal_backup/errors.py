"""The errors the backup raises. Every message is words the user can act on: it ends up in
status.json, the brief and the terminal.
"""


class BackupError(Exception):
    """Something kept the backup, or a restore, from doing its job."""


class KeyMissing(BackupError):
    """There's a repo but no key file."""


class WrongKey(BackupError):
    """The key doesn't open the repo."""


class LocalDamage(BackupError):
    """The local repo failed a check, or a file in it doesn't match its name."""


class NotFinished(BackupError):
    """A program hit its time limit, or the repo was locked. It says nothing about the data."""


class TargetError(BackupError):
    """The off-PC target couldn't be read or written."""


class TargetMismatch(BackupError):
    """The target holds another repo's files."""


class RestoreRefused(BackupError):
    """A restore that would be unsafe."""
