"""OwnerInbox: owner commands waiting for an answer, in .state/owner_inbox.json.

The watcher adds each accepted owner row before it moves the watermark, and the
daemon removes a command only once it has been answered, so a daemon restart
(or a crash mid-answer) never drops one: the next daemon answers it again.
Commands are deduped by message id, against the queue and the ids answered
lately, so a re-read row is never queued twice. A command keeps its send
time, and `drop_expired` removes any past the router's MAX_COMMAND_AGE, so a
command that waited out a long outage is never run late. Every read-modify-write is
under .state/rcs.lock (DESIGN.md 10). The file holds the owner's own command text,
which the gmcli store next to it holds anyway.
"""

from dataclasses import dataclass
from datetime import datetime

from signal_jsonstate import read_json_object, state_lock, write_json_atomic

from rcs_tool.archive import ArchiveRow
from rcs_tool.config import StatePaths
from rcs_tool.owner.router import MAX_COMMAND_AGE

# Answered ids kept for the dedupe; far more than one poll could ever re-read.
DONE_IDS_KEPT = 200


@dataclass(frozen=True)
class OwnerCommand:
    """One queued command.

    Attributes:
        message_id: gmcli's message id (the dedupe key).
        text: The owner's text, as the archive holds it.
        timestamp_ms: When they sent it.
    """

    message_id: str
    text: str
    timestamp_ms: int


class OwnerInbox:
    """The persistent owner-command queue, oldest first."""

    def __init__(self, paths: StatePaths) -> None:
        """Args: paths: where owner_inbox.json and rcs.lock live."""
        self._paths = paths

    def add(self, rows: list[ArchiveRow]) -> None:
        """Queue each row not already queued or answered.

        Raises:
            StateFileError: The lock or the file failed.
        """
        if not rows:
            return
        with state_lock(self._paths.lock):
            queue, done = self._read()
            known = {command["id"] for command in queue} | set(done)
            for row in rows:
                if row.message_id not in known:
                    queue.append({"id": row.message_id, "text": row.body, "ts": row.timestamp_ms})
                    known.add(row.message_id)
            self._write(queue, done)

    def pending(self) -> list[OwnerCommand]:
        """The queued commands, oldest first.

        Raises:
            StateFileError: The file exists but can't be read.
        """
        queue, _ = self._read()
        return [OwnerCommand(command["id"], command["text"], command["ts"]) for command in queue]

    def drop_expired(self, now: datetime) -> list[str]:
        """Remove commands older than MAX_COMMAND_AGE (as the router refuses old rows).

        Returns:
            The dropped message ids.

        Raises:
            StateFileError: The lock or the file failed.
        """
        cutoff_ms = (now - MAX_COMMAND_AGE).timestamp() * 1000
        if all(command.timestamp_ms >= cutoff_ms for command in self.pending()):
            return []  # the usual case: no lock, no write
        with state_lock(self._paths.lock):
            queue, done = self._read()
            expired = [command["id"] for command in queue if command["ts"] < cutoff_ms]
            kept = [command for command in queue if command["ts"] >= cutoff_ms]
            self._write(kept, [*done, *expired][-DONE_IDS_KEPT:])
        return expired

    def remove(self, message_id: str) -> None:
        """Drop an answered command and remember its id.

        Raises:
            StateFileError: The lock or the file failed.
        """
        with state_lock(self._paths.lock):
            queue, done = self._read()
            queue = [command for command in queue if command["id"] != message_id]
            done = [*done, message_id][-DONE_IDS_KEPT:]
            self._write(queue, done)

    def _read(self) -> tuple[list[dict], list[str]]:
        """The queue and done ids; malformed entries (a hand edit) are skipped."""
        raw = read_json_object(self._paths.owner_inbox)
        queue = [
            command
            for command in raw.get("queue", [])
            if isinstance(command, dict)
            and isinstance(command.get("id"), str)
            and isinstance(command.get("text"), str)
            # bool is an int subclass; an entry without a real time is malformed.
            and type(command.get("ts")) is int
        ]
        done = [message_id for message_id in raw.get("done", []) if isinstance(message_id, str)]
        return queue, done

    def _write(self, queue: list[dict], done: list[str]) -> None:
        write_json_atomic(self._paths.owner_inbox, {"queue": queue, "done": done})
