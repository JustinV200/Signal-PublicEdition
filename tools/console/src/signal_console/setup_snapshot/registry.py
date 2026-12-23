"""The one StatusCache per setup runner."""

import weakref

from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot.cache import StatusCache

_CACHES: "weakref.WeakKeyDictionary[SetupRunner, StatusCache]" = weakref.WeakKeyDictionary()


def status_cache_for(runner: SetupRunner) -> StatusCache:
    """The one StatusCache of this setup runner (made on first use)."""
    cache = _CACHES.get(runner)
    if cache is None:
        cache = _CACHES[runner] = StatusCache(runner)
    return cache
