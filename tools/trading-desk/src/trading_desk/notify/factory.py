"""Builds the Notifier the [notifier] config asks for."""

from trading_desk.config import Notifier as NotifierConfig
from trading_desk.notify.base import LogNotifier, Notifier
from trading_desk.notify.rcs import RcsNotifier
from trading_desk.notify.webhook import WebhookNotifier


def build_notifier(config: NotifierConfig) -> Notifier:
    """The backend for config.kind ("rcs", "webhook" or "none").

    Raises:
        ValueError: An unknown kind (parse_notifier already rejects these).
    """
    if config.kind == "rcs":
        return RcsNotifier()
    if config.kind == "webhook":
        return WebhookNotifier(config.webhook_url.reveal())
    if config.kind == "none":
        return LogNotifier()
    raise ValueError(f"unknown notifier kind {config.kind!r}")
