"""ReportError: why a join report or an opt-in choice was refused, in words for the person.

Part of membership/report.
"""


class ReportError(ValueError):
    """A report or opt-in step was refused; the message is words for the user."""
