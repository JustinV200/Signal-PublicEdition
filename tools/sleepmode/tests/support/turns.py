"""A scripted scheduler: actors on their own threads, only ever one of them running.

An actor hands the turn back with switch(), which every fake calls, so a seed that picks
who runs next replays exactly. A killed actor is never resumed: it's parked for good, so
none of its handlers run, as with a killed process.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field


class Stop(BaseException):
    """Unwinds a parked actor once the run is over."""


@dataclass(eq=False)
class Actor:
    name: str
    go: threading.Event = field(default_factory=threading.Event)
    done: bool = False
    killed: bool = False
    is_wake: bool = False  # only a wake may go ahead without the lock
    is_unlocked: bool = False  # it is doing so
    error: BaseException | None = None
    thread: threading.Thread | None = None

    @property
    def is_runnable(self) -> bool:
        return not (self.done or self.killed)


class Turns:
    """Who exists and who's running."""

    def __init__(self) -> None:
        self.actors: list[Actor] = []
        self._back = threading.Event()
        self._local = threading.local()
        self._closing = False

    @property
    def current(self) -> Actor:
        return self._local.actor

    def spawn(self, name: str, run: Callable[[], object]) -> Actor:
        actor = Actor(name)

        def body() -> None:
            self._local.actor = actor
            actor.go.wait()
            actor.go.clear()
            try:
                if not self._closing:
                    run()
            except Stop:
                pass
            except BaseException as error:
                actor.error = error
            finally:
                actor.done = True
                self._back.set()

        actor.thread = threading.Thread(target=body, daemon=True)
        actor.thread.start()
        self.actors.append(actor)
        return actor

    def switch(self) -> None:
        """Called by the running actor: let the scheduler pick again. A no-op for the
        scheduler's own thread (the checks at the end)."""
        actor = getattr(self._local, "actor", None)
        if actor is None:
            return
        if self._closing:
            raise Stop
        self._back.set()
        actor.go.wait()
        actor.go.clear()
        if self._closing:
            raise Stop

    def resume(self, actor: Actor) -> None:
        actor.go.set()
        assert self._back.wait(timeout=20), f"{actor.name} never gave the turn back"
        self._back.clear()

    def close(self) -> None:
        self._closing = True
        for actor in self.actors:
            if not actor.done:
                self.resume(actor)
            actor.thread.join(timeout=20)
