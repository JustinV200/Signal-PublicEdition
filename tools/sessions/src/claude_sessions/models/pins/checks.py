"""The pin checks running in the daemon, and what each found.

A check outlives the page and the console's reply limit, so it runs in the background and
its state is read with the model list. An answer waits, with no time limit, until the owner
approves it (the console writes the pin) or cancels it.
"""

import asyncio
import logging
import time
from collections.abc import Collection
from pathlib import PurePosixPath
from typing import Any

from claude_sessions.models.abliterated import Pin
from claude_sessions.models.choices import ModelChoices
from claude_sessions.models.pins.found import CantCheck
from claude_sessions.models.pins.verify import CHANGED_WORDS, build_pin, require_pinned
from claude_sessions.models.ref import ModelRef

logger = logging.getLogger(__name__)


class Checks:
    """Each model's running or finished pin check, by "local/<id>"."""

    def __init__(self) -> None:
        self._running: dict[str, tuple[asyncio.Task, float]] = {}
        self._found: dict[str, dict] = {}
        self._problems: dict[str, str] = {}
        # The pin a launch found the file no longer matching.
        self._changed: dict[str, Pin] = {}

    def start(self, ref: ModelRef, choices: ModelChoices, listed: Collection[str]) -> None:
        """Begin checking `ref`'s file for approval; a running check is left alone."""
        name = ref.stored
        if name in self._running:
            return
        self._found.pop(name, None)
        self._problems.pop(name, None)
        # `_changed` stays: Cancel must not make a changed file look pinned again.
        task = asyncio.create_task(self._run(ref, choices, listed), name=f"pin-{name}")
        self._running[name] = (task, time.time())

    def stop(self, name: str) -> None:
        """Stop the check, or drop its answer (Cancel)."""
        running = self._running.pop(name, None)
        if running is not None:
            running[0].cancel()
        self._found.pop(name, None)
        self._problems.pop(name, None)

    def entry(self, name: str) -> dict | None:
        """The pin waiting for approval, in the settings file's shape, or None."""
        return self._found.get(name)

    async def require(self, ref: ModelRef, choices: ModelChoices) -> None:
        """require_pinned, remembering a changed file so the page can say so."""
        try:
            await require_pinned(ref, choices)
        except CantCheck as error:
            pin = choices.abliterated.pins.get(ref.stored or "")
            if str(error) == CHANGED_WORDS and pin is not None:
                self._changed[ref.stored] = pin
            raise

    def state(self, name: str, pin: Pin | None) -> dict[str, Any]:
        """What the page says about `name`, given its pin in the settings. No local paths."""
        found = self._found.get(name)
        if found is not None and pin is not None and _same(found, pin):
            del self._found[name]  # Approved: the settings hold it now.
            self._changed.pop(name, None)
            found = None
        if name in self._running:
            return {"state": "checking", "since": self._running[name][1]}
        if found is not None:
            return {"state": "to_approve"} | _shown(found)
        if name in self._problems:
            return {"state": "cant_check", "problem": self._problems[name]}
        if pin is None:
            return {"state": "none"}
        if self._changed.get(name) == pin:
            return {"state": "changed", "normal": pin.normal}
        return {"state": "pinned", "pinned_on": pin.pinned_on, "normal": pin.normal}

    async def _run(self, ref: ModelRef, choices: ModelChoices, listed: Collection[str]) -> None:
        name = ref.stored
        try:
            self._found[name] = await build_pin(ref, choices, listed)
        except (CantCheck, OSError) as error:
            logger.info("pin check of %s: %s", name, error)
            self._problems[name] = str(CantCheck()) if isinstance(error, OSError) else str(error)
        finally:
            # A stopped check's finally must not forget a newer one.
            if self._running.get(name, (None,))[0] is asyncio.current_task():
                del self._running[name]


def _same(entry: dict, pin: Pin) -> bool:
    # The paths too: a renamed file has the same hash, and its new path has to be saved.
    files = [(file["path"], file["sha256"]) for file in entry["files"]]
    return (
        entry["server"] == pin.server
        and files == [(file.path, file.sha256) for file in pin.files]
        and entry["digest"] == pin.digest
    )


def _shown(entry: dict) -> dict[str, Any]:
    files = entry["files"]
    return {
        "file": PurePosixPath(files[0]["path"]).name if files else "",
        "more_files": max(len(files) - 1, 0),
        "size": sum(file["size"] for file in files),
        "sha256": files[0]["sha256"] if files else entry["digest"],
        "uploader": entry["uploader"],
    }


checks = Checks()
