"""Decide whether an element's text matches a list of sensitive-action patterns.

ConfirmRules (confirm_rules.py) keeps one ActionRules per [gates] always_confirm
category; the patterns come from browser_tool.config.CATEGORY_PATTERNS and the
owner's [gates] patterns. Matching is case-insensitive against the accessible
name and the live element text.
"""

import re
from collections.abc import Sequence

from browser_tool.gates.custom_patterns import CouldntCheck, CustomPatterns


class ActionRules:
    """Compiled sensitive-action patterns."""

    def __init__(self, patterns: Sequence[str], *, timed: bool = False):
        """Compile the patterns.

        Args:
            patterns: The regexes, matched case-insensitively.
            timed: True for the owner's own patterns: they match in a worker process
                under a time limit (custom_patterns.py), and a timeout counts as a
                match (fail toward asking). The built-in patterns match in-process.

        Raises:
            re.error: If a pattern is not a valid regex (config validates this first).
        """
        self._patterns = [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
        self._timed = CustomPatterns(patterns) if timed else None

    def find_match(self, texts: Sequence[str]) -> str | CouldntCheck | None:
        """Return the first pattern that matches any of `texts`, or None.

        A timed set returns COULDNT_CHECK when it could not check in time.

        Args:
            texts: Candidate texts, e.g. the accessible name and the element's text.
        """
        candidates = [text for text in texts if text]
        if self._timed:
            return self._timed.find_match(candidates)
        for pattern in self._patterns:
            if any(pattern.search(text) for text in candidates):
                return pattern.pattern
        return None

    def close(self) -> None:
        """Stop the worker of a timed set (a no-op otherwise)."""
        if self._timed:
            self._timed.close()
