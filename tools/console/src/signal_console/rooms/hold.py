"""One read shared for a short time, so several askers make one set of daemon calls."""

import asyncio
from collections.abc import Awaitable, Callable

from signal_console.rooms.errors import RoomsError


class Hold[T]:
    """Keeps a read's result (or its RoomsError) for `every_s` seconds."""

    def __init__(self, every_s: float, clock: Callable[[], float]) -> None:
        self._every_s = every_s
        self._clock = clock
        self._lock = asyncio.Lock()
        self._generation = 0  # moved by drop(), so an older read is never kept
        self._held: tuple[float, T | None, RoomsError | None] | None = None
        self._family: list[Hold[T]] = [self]  # this one and its twins, dropped together

    def twin(self) -> "Hold[T]":
        """A hold with a value of its own, for a reader who sees something else. `drop()` on
        either one forgets both."""
        other: Hold[T] = Hold(self._every_s, self._clock)
        self._family.append(other)
        other._family = self._family
        return other

    async def get(self, read: Callable[[], Awaitable[T]]) -> T:
        """The held result, or `read()`'s.

        Raises:
            RoomsError: The read failed (held like a value). Other exceptions aren't held.
        """
        async with self._lock:
            held = self._held
            if held is None or self._clock() - held[0] >= self._every_s:
                held = await self._read(read)
        _, value, error = held
        if error is not None:
            raise error.with_traceback(None)  # the same object each time; don't grow it
        return value

    def drop(self) -> None:
        """Forget what this one and its twins hold, and keep no read that is already running."""
        for hold in self._family:
            hold._generation += 1
            hold._held = None

    async def _read(
        self, read: Callable[[], Awaitable[T]]
    ) -> tuple[float, T | None, RoomsError | None]:
        generation = self._generation
        value, failure = None, None
        try:
            value = await read()
        except RoomsError as error:
            failure = error
        held = (self._clock(), value, failure)
        if generation == self._generation:
            self._held = held
        return held
