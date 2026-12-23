"""Daemon: one tick fires the due time slots, takes queued run requests, then events.

Each tick reloads the item store if items.json changed, runs each unpaused item's due
slot (find_due: the latest slot, if under the catch-up window late), then every queued
Run now or test run, then the event items (watch.py: polls that are due and the events
posted since the last tick, chain events from this tick's runs included). A slot is
marked handled only after its run is logged and saved, so a crash mid-run leaves the
item due again; within one daemon a handled slot never runs again, and `daemon.lock`
keeps a second daemon from running it too.
"""

import logging
from datetime import datetime, timedelta

from signal_scheduler.checks import CheckContext
from signal_scheduler.daemon.execute import DaemonDeps, Job
from signal_scheduler.daemon.run_state import RunState
from signal_scheduler.daemon.slots import find_due
from signal_scheduler.daemon.watch import EventWatch
from signal_scheduler.guards import Facts
from signal_scheduler.items import is_creator
from signal_scheduler.store import ItemStore, StoreError, take_queued_runs
from signal_scheduler.triggers import trigger_kind
from signal_scheduler.validate import prepare_for_save, validate_item

log = logging.getLogger(__name__)

TEST_PREFIX = "test:"


class Daemon:
    """The scheduler's engine; `tick(now)` is called every few seconds."""

    def __init__(self, deps: DaemonDeps) -> None:
        """Args: deps: the state folder, settings, clients and runners."""
        self._deps = deps
        self._store = ItemStore(deps.state_dir)
        self._state = RunState(deps.state_dir)
        self._watch = EventWatch(deps, self._state)
        self._executor = self._watch.executor
        self._items: list[dict] = []
        self._items_stamp: int | None = None

    def post_event(self, event: dict) -> None:
        """Queue an event (a sessions daemon agent event) for the next tick; thread-safe."""
        self._watch.post(event)

    def tick(self, now: datetime) -> None:
        """Fire every due slot, take queued run requests, then fire event items.

        Raises:
            OSError: The run memory couldn't be saved.
        """
        facts = Facts(self._deps.run_tool, self._deps.settings, now)
        items = self._load_items()
        self._state.keep_only({item["id"] for item in items})
        for item in items:
            self._fire_if_due(item, now, facts)
        by_id = {item["id"]: item for item in items}
        for request in take_queued_runs(self._deps.state_dir):
            self._run_request(request, by_id, now, facts)
            self._state.save()
        self._watch.tick(items, now, facts)

    def _fire_if_due(self, item: dict, now: datetime, facts: Facts) -> None:
        kind = trigger_kind(item["trigger"]["kind"])
        # Paused items wait; event triggers (no fixed times) are the EventWatch's.
        if item.get("paused") or kind is None or kind.next_runs is None:
            return
        catchup = timedelta(hours=self._deps.settings.catchup_hours)
        due = find_due(item["trigger"], kind.next_runs, self._anchor(item, now), now, catchup)
        if due.missed_at is None and due.run_at is None:
            return
        if due.missed_at is not None:
            self._executor.record_missed(item, due.missed_at, now)
        if due.run_at is not None:
            self._executor.run(Job(item, item["id"], item["id"]), facts, now)
        self._state.set_slot(item["id"], now)
        self._state.save()

    def _anchor(self, item: dict, now: datetime) -> datetime:
        """Slots at or before this are handled: the later of the last handled time and the
        item's last change (so a resumed or edited item doesn't catch up on old slots)."""
        try:
            changed = datetime.fromisoformat(item["updated_at"])
        except (KeyError, TypeError, ValueError):
            changed = now
        handled = self._state.slot(item["id"])
        return changed if handled is None or handled < changed else handled

    def _run_request(
        self, request: dict, items: dict[str, dict], now: datetime, facts: Facts
    ) -> None:
        # TODO: request files carry no token, so `creator` is trusted as written
        # (README, "The write token": known gap, D14).
        creator = request.get("creator")
        request_id = str(request.get("request_id", "?"))
        if not is_creator(creator):
            log.warning("dropped run request %s: no valid creator", request_id)
            return
        if "item_id" in request:
            item = items.get(request["item_id"])
            if item is None:
                when, outcome = "?", ("skipped", "the item was deleted before it could run")
                self._executor.record(str(request["item_id"]), when, outcome, now)
                return
            self._executor.run(Job(item, item["id"], item["id"], creator), facts, now)
            return
        test_id = TEST_PREFIX + request_id
        item = request.get("item")
        context = CheckContext(now=now, settings=self._deps.settings)
        errors = validate_item(item, context)
        if errors:
            words = "; ".join(f"{field}: {error}" for field, error in sorted(errors.items()))
            outcome = ("failed", f"the test item isn't valid: {words}")
            self._executor.record(test_id, "?", outcome, now)
            return
        unsaved = {**prepare_for_save(item, context), "id": "test", "created_by": creator}
        self._executor.run(Job(unsaved, test_id, None, creator), facts, now)

    def _load_items(self) -> list[dict]:
        """The stored items, read again only when items.json changed; a broken file keeps
        the last good items (logged)."""
        try:
            stamp = self._store.items_file.stat().st_mtime_ns
        except FileNotFoundError:
            stamp = None
        if stamp == self._items_stamp and stamp is not None:
            return self._items
        try:
            self._items = self._store.load()
        except StoreError as error:
            log.error("keeping the last good items: %s", error)
            return self._items
        self._items_stamp = stamp
        return self._items
