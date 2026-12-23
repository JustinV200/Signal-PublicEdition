"""The writer's one error type, kept apart so the scanner and the editor can both raise it."""


class RulesWriteError(ValueError):
    """The config text can't be rewritten cleanly; the message is words for the owner."""
