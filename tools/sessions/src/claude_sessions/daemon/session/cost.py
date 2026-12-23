"""CostMeter: turns the agent's running cost total into the cost of each turn.

A ManagedSession adds what it returns to its record's cost_usd at each turn end.

The CLI's total belongs to the Claude session, not the process (measured on 2.1.354):
a resumed session reports what it had already cost plus the new turns, so a resume
starts from the total already counted (the record's cli_total_usd).

The CLI only saves its total when it exits cleanly, so after a hard kill a resume can
report less than was counted. So a process's first total never counts as a restart from
zero: below the baseline, or with no baseline, it only sets the baseline (one turn too
little beats counting the old total again). Any later lower total is a restart from
zero: a /clear starts a new Claude session that reports 0, so a new session id needs no
handling of its own.
"""


class CostMeter:
    """Remembers the last running total the agent reported."""

    def __init__(self, baseline: float | None = 0.0) -> None:
        """Start from baseline (see restart)."""
        self.restart(baseline)

    @property
    def total_usd(self) -> float | None:
        """The last running total, to save for a resume; None while unknown."""
        return self._total_usd

    def restart(self, baseline: float | None = 0.0) -> None:
        """A new agent process starts.

        Args:
            baseline: The total already counted for its Claude session: 0.0 for a new
                session, None when a resumed session's counted total isn't known.
        """
        self._total_usd = baseline
        self._is_first_total = True

    def added(self, total_usd: float | None) -> float:
        """The cost since the last total.

        Args:
            total_usd: The running total the turn end reported, or None.

        Returns:
            The cost to add. 0.0 when no total was reported, and for a process's first
            total when the baseline is unknown or higher than it.
        """
        if total_usd is None:
            return 0.0
        previous, self._total_usd = self._total_usd, total_usd
        is_first, self._is_first_total = self._is_first_total, False
        if previous is None:
            return 0.0
        if total_usd < previous:
            if is_first:
                return 0.0
            previous = 0.0
        return total_usd - previous
