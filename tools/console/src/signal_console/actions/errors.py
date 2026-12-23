"""ActionError: the one error a console button's check raises (shared by plans and sleep_plans)."""


class ActionError(ValueError):
    """The action can't run: unknown, or a bad or stale argument."""
