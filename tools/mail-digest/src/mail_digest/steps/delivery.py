"""Where a runner's announcements go: spoken through audiohub, or to the brief.

With Voice set up and read_aloud on, they're spoken as always (a hub that isn't
running means a retry next run). Otherwise nothing is spoken: each announcement goes
to the owner's brief as a heads-up instead, once per key, and counts as delivered
(a failed brief call is logged, never retried), so no list of unspoken items grows.
"""

import functools
from collections.abc import Callable

from mail_digest.announce import send_notify, speaks
from mail_digest.steps.brief_log import MAX_TITLE_CHARS, log_heads_up


def notify_for(
    source: str,
    speak: Callable[[], bool] = speaks,
    to_brief: Callable[..., bool] = log_heads_up,
) -> Callable[[str], bool]:
    """The notify(text) function for a runner (source "mail-digest" or "assignment-check")."""
    if speak():
        return functools.partial(send_notify, source=source)

    def brief_instead(text: str) -> bool:
        # The words come from the mail, so untrusted. The detail is only for a text the
        # title would cut. Best effort: log_heads_up logs its own failure.
        detail = text if len(text) > MAX_TITLE_CHARS else ""
        to_brief(text, detail, source, untrusted=True)
        return True

    return brief_instead
