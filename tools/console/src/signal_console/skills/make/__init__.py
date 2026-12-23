"""Public API of signal_console.skills.make: Make one with Claude, the console's side (plan D11).

`make_request(idea, rows)` checks `skill-creator` is installed and frames the scratch run;
`scratch_ids(daemon)` and `watch_make(...)` then follow the scratch manager to its draft,
import it into quarantine and remove the manager. `MakeRefused` carries the reason in words.
"""

from signal_console.skills.make.start import MAX_IDEA_CHARS, MakeRefused, make_request
from signal_console.skills.make.watch import MakeOutcome, WatchTimings, scratch_ids, watch_make

__all__ = [
    "MAX_IDEA_CHARS",
    "MakeOutcome",
    "MakeRefused",
    "WatchTimings",
    "make_request",
    "scratch_ids",
    "watch_make",
]
