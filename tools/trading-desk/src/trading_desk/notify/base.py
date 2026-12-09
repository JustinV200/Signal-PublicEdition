"""The Notifier interface and the log-only backend (spec 7.12).

Sync on purpose: the daemon calls it through asyncio.to_thread so a slow text never blocks
the event loop. No notifier raises: failure is logged and send returns False.
"""

import logging

log = logging.getLogger(__name__)


class Notifier:
    """Sends short plain texts to the owner. Subclasses override send (and maybe brief)."""

    def send(self, text: str) -> bool:
        """Send one short text. True if accepted (not proof it arrived); never raises."""
        raise NotImplementedError

    def brief(self, title: str, detail: str) -> bool:
        """Also log the daily summary to the brief (private config only). False if unsupported."""
        # TODO: no backend implements this yet; it needs a `brief log` CLI in tools/brief.
        return False


class LogNotifier(Notifier):
    """kind "none": the text goes to the log only."""

    def send(self, text: str) -> bool:
        log.info("notify (log only): %s", text)
        return True
