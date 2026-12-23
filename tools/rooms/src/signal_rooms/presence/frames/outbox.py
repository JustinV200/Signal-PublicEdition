"""Outbox: sends presence, typing and receipt frames without ever making the caller wait.

Part of presence/frames. It keeps only the newest frame per (node, type, room, thread) and has one
send in flight per node, so a dead peer costs one pool thread for SEND_TIMEOUT_MS and never
builds a queue. Nothing is retried: the next heartbeat, keystroke or batch replaces it.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from signal_rooms.sidecar import MsgLink, SidecarError
from signal_rooms.wire import FrameError, encode_request, parse_reply

log = logging.getLogger(__name__)

SEND_TIMEOUT_MS = 3000
CLOSE_WAIT_S = 2.0
WORKERS = 8

Frame = tuple[str, str | None, dict]  # (frame type, room id, body)


class Outbox:
    """Thread-safe; its lock is a leaf. Callbacks run on pool threads with no lock held."""

    def __init__(
        self,
        link: Callable[[], MsgLink | None],
        on_answer: Callable[[str], None],
        on_fail: Callable[[str], None],
    ) -> None:
        """`on_answer(node)` after an ok reply; `on_fail(node)` after anything else."""
        self._link, self._on_answer, self._on_fail = link, on_answer, on_fail
        self._lock = threading.Condition()
        self._waiting: dict[str, dict[tuple, Frame]] = {}  # node -> slot -> newest frame
        self._busy: set[str] = set()
        self._closed = False
        self._pool = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="presence-send")

    def put(self, node: str, frame_type: str, room_id: str | None, body: dict) -> None:
        """Queue the frame for `node`, replacing an unsent one in the same slot; returns at once."""
        with self._lock:
            if self._closed:
                return
            slot = (frame_type, room_id, body.get("thread"))
            self._waiting.setdefault(node, {})[slot] = (frame_type, room_id, dict(body))
            if node not in self._busy:
                self._busy.add(node)
                self._pool.submit(self._send_next, node)

    def drop(self, frame_type: str) -> None:
        """Forget every waiting frame of this type (one already being sent still goes)."""
        with self._lock:
            for slots in self._waiting.values():
                for slot in [s for s in slots if s[0] == frame_type]:
                    del slots[slot]

    def close(self) -> None:
        """Give waiting frames CLOSE_WAIT_S to leave, then stop for good."""
        with self._lock:
            self._lock.wait_for(lambda: not self._busy, CLOSE_WAIT_S)
            self._closed = True
            self._waiting.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _send_next(self, node: str) -> None:
        """Send one of the node's frames, then queue the next, so nodes take turns."""
        with self._lock:
            slots = self._waiting.get(node)
            frame = slots.pop(next(iter(slots))) if slots else None
        try:
            if frame is not None:
                self._send(node, *frame)
        except Exception:  # a pool thread would swallow it silently
            log.exception("presence: a send failed")
        finally:
            with self._lock:
                if self._waiting.get(node) and not self._closed:
                    self._pool.submit(self._send_next, node)
                else:
                    self._waiting.pop(node, None)
                    self._busy.discard(node)
                    self._lock.notify_all()

    def _send(self, node: str, frame_type: str, room_id: str | None, body: dict) -> None:
        link = self._link()
        ok = False
        try:
            if link is not None:
                frame = encode_request(frame_type, room_id, body)
                reply = link.send(node, frame, timeout_ms=SEND_TIMEOUT_MS)
                ok = parse_reply(reply["frame"], frame_type).ok
        except SidecarError as error:
            log.debug("presence: send to %s failed: %s", node[:12], error)
            with self._lock:  # unreachable: don't spend a timeout on each of its other frames
                self._waiting.pop(node, None)
        except FrameError as error:
            log.debug("presence: bad frame for %s: %s", node[:12], error)
        (self._on_answer if ok else self._on_fail)(node)
