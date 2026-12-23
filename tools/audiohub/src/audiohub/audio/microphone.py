"""Live microphone input as an async stream of fixed-size 16 kHz mono frames.

PortAudio calls `_on_audio` on its own audio thread. That callback only copies
the block and hands it to the asyncio loop with `call_soon_threadsafe`.
Resampling and framing happen on the loop thread, and the frames go into an
asyncio.Queue that `frames()` drains. The STT segmenter is the usual consumer.
"""

import asyncio
import contextlib
import functools
import logging
from collections.abc import AsyncIterator
from types import TracebackType
from typing import Any

import numpy as np
import sounddevice as sd

from audiohub.audio import devices as device_module
from audiohub.audio.endpoint_fingerprint import endpoint_fingerprint
from audiohub.audio.framing import FrameChunker
from audiohub.audio.resample import StreamResampler
from audiohub.audio.selection import AUTO, is_auto
from audiohub.audio.streams import (
    close_stream,
    open_mono_stream,
    open_stream_count,
    rescan_count,
    start_stream,
)

logger = logging.getLogger(__name__)

# Frames buffered for a slow consumer before new ones are dropped
# (1000 x 512 samples at 16 kHz is about 32 seconds of audio).
MAX_QUEUED_FRAMES = 1000

# How often the active audio endpoints are compared. Only when they change is the
# stream re-opened on whatever the device spec selects now, so a headset that
# connects or disconnects takes over (or hands back) the mic.
# shortcut: polling, not device-change events; a re-open still leaves a short gap
# because PortAudio can only re-scan with no stream open.
DEVICE_RECHECK_S = 3.0


class Microphone:
    """Async context manager that streams mono float32 frames from an input device.

    Usage:
        async with Microphone("auto") as mic:
            async for frame in mic.frames():
                ...

    Set `paused = True` to drop incoming audio (e.g. while Claude speaks).
    Only one consumer may iterate `frames()`.
    """

    def __init__(
        self, device: str | int | None = AUTO, frame_samples: int = 512, target_rate: int = 16000
    ) -> None:
        """Prepare the microphone; the device is resolved and opened on `async with`.

        Args:
            device: "auto" (or None), a name substring, or an index; see `select_device`.
            frame_samples: Exact samples per yielded frame.
            target_rate: Sample rate of the yielded frames in Hz.

        Raises:
            ValueError: If `frame_samples` or `target_rate` is not positive.
        """
        if target_rate <= 0:
            raise ValueError(f"target_rate must be positive, got {target_rate}")
        self._device_spec = device
        self._target_rate = target_rate
        self._chunker = FrameChunker(frame_samples)
        self._queue: asyncio.Queue[np.ndarray | None] = asyncio.Queue(MAX_QUEUED_FRAMES)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stream: sd.InputStream | None = None
        self._resampler: StreamResampler | None = None
        self._native_rate = 0
        self._paused = False
        self._has_warned_overflow = False
        self._failing: set[str] = set()  # follower failure streaks already logged
        self._follower: asyncio.Task[None] | None = None
        self._generation = 0
        self._reopening: asyncio.Future[bool] | None = None

    @property
    def paused(self) -> bool:
        """Whether incoming audio is currently being dropped."""
        return self._paused

    @paused.setter
    def paused(self, value: bool) -> None:
        # Starting a pause discards half-built frames and resampler state so
        # audio from before and after the pause never ends up in one frame.
        # Before the stream opens there is no native rate and nothing to reset.
        if value and not self._paused and self._native_rate:
            self._chunker.clear()
            self._resampler = StreamResampler(self._native_rate, self._target_rate)
        self._paused = value

    async def __aenter__(self) -> "Microphone":
        """Select the device now (indexes change on reconnect), open and start it.

        Raises:
            AudioStreamError: If the device can't be opened or started. A stream
                that fails to start is closed, not leaked.
        """
        self._loop = asyncio.get_running_loop()
        self._generation = 1
        stream = self._new_stream(self._generation)
        self._adopt(stream)
        start_stream(stream)
        self._follower = asyncio.create_task(self._follow_device())
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop the stream and end any `frames()` iteration."""
        if self._follower is not None:
            self._follower.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._follower
            self._follower = None
        if self._reopening is not None:
            # The reopen runs in a worker thread that cancelling can't stop; wait
            # for it so its stream is closed below, not leaked or closed twice.
            with contextlib.suppress(Exception):
                await self._reopening
        if self._stream is not None:
            close_stream(self._stream)
            self._stream = None
        self._end_frames()

    def _new_stream(self, generation: int) -> sd.InputStream:
        # Each stream's callback carries its generation so a closed stream's
        # late blocks can't reach the next stream's resampler.
        callback = functools.partial(self._on_audio, generation)
        return open_mono_stream("input", self._device_spec, callback)

    def _adopt(self, stream: sd.InputStream) -> None:
        # A new device may have a new native rate, so the pipeline restarts.
        self._native_rate = int(stream.samplerate)
        self._resampler = StreamResampler(self._native_rate, self._target_rate)
        self._chunker.clear()
        self._stream = stream

    async def _follow_device(self) -> None:
        # Re-open only when the set of active endpoints changes (a headset came
        # or went), never on a timer alone: a re-open cuts speech and can flip a
        # Bluetooth headset between profiles. On Linux an "auto" stream follows
        # the system default by itself, so there is nothing to do.
        # shortcut: any endpoint change reopens the mic, even one that leaves the
        # selected device unchanged (say an HDMI monitor appearing); upgrade by
        # comparing the selection before and after if the extra gap bothers.
        if device_module.USES_PIPEWIRE and is_auto(self._device_spec):
            return
        known: frozenset[str] | None = None  # None until the first successful check
        while True:
            try:
                current = await asyncio.to_thread(endpoint_fingerprint)
            except Exception:  # a sound system hiccup: keep polling
                self._note_failure("endpoints", "could not list the active audio endpoints")
                current = known
            else:
                self._note_recovery("endpoints")
            if known is None or current != known and await self._try_reopen():
                known = current
            await asyncio.sleep(DEVICE_RECHECK_S)

    async def _try_reopen(self) -> bool:
        """Reopen the mic on the newly selected device; True if that saw a fresh device list."""
        if open_stream_count() > 1:
            # The speaker or a chime holds a stream open: PortAudio can't rescan
            # (so the pick would come from a stale list) and closing the mic
            # would deafen barge-in. Retry at a later check.
            return False
        try:
            # False after a reopen made while a chime opened mid-swap: the pick came
            # from a stale list, so the change still counts as unseen.
            is_fresh = await self._reopen()
        except Exception:  # keep following: the next check retries
            self._note_failure("reopen", "microphone could not reopen on the new device")
            return False
        self._note_recovery("reopen")
        return is_fresh

    def _note_failure(self, key: str, message: str) -> None:
        # A persistent failure (audio service down, the only mic gone) repeats at
        # every poll: log its traceback once per streak, then only at debug level.
        if key in self._failing:
            logger.debug(message, exc_info=True)
        else:
            self._failing.add(key)
            logger.exception(message)

    def _note_recovery(self, key: str) -> None:
        if key in self._failing:
            self._failing.discard(key)
            logger.info("microphone follower recovered: %s works again", key)

    async def _reopen(self) -> bool:
        """Swap to the device the spec selects now; True if PortAudio's list was re-scanned."""
        old, self._stream = self._stream, None
        self._generation += 1
        generation = self._generation

        # One worker call for the whole swap (rescan, WASAPI open and start stay off
        # the loop). Blocks of the old generation are dropped, so adopting the new
        # stream's pipeline from this thread before it starts is safe.
        def swap() -> bool:
            if old is not None:
                close_stream(old)
            scans_before = rescan_count()
            stream = self._new_stream(generation)
            self._adopt(stream)
            start_stream(stream)
            return rescan_count() != scans_before

        self._reopening = asyncio.ensure_future(asyncio.to_thread(swap))
        return await asyncio.shield(self._reopening)

    async def frames(self) -> AsyncIterator[np.ndarray]:
        """Yield float32 mono frames of exactly `frame_samples` at `target_rate`.

        Iteration ends when the context manager exits.
        """
        while True:
            frame = await self._queue.get()
            if frame is None:
                return
            yield frame

    def _on_audio(
        self, generation: int, indata: np.ndarray, frame_count: int, time_info: Any, status: Any
    ) -> None:
        # PortAudio audio thread: keep this minimal. indata is reused by
        # PortAudio after we return, so copy it before handing it over.
        block = indata[:, 0].copy()
        status_text = str(status) if status else ""
        try:
            self._loop.call_soon_threadsafe(self._accept_block, generation, block, status_text)
        except RuntimeError as error:
            # The loop has closed, so nobody can receive audio: stop the stream.
            raise sd.CallbackAbort from error

    def _accept_block(self, generation: int, block: np.ndarray, status_text: str) -> None:
        # asyncio loop thread. Blocks from a replaced stream are dropped.
        if generation != self._generation:
            return
        if status_text:
            logger.warning("microphone stream status: %s", status_text)
        if self._paused or self._resampler is None:
            return
        for frame in self._chunker.push(self._resampler.process(block)):
            self._enqueue(frame)

    def _enqueue(self, frame: np.ndarray) -> None:
        try:
            self._queue.put_nowait(frame)
        except asyncio.QueueFull:
            if not self._has_warned_overflow:
                logger.warning("microphone consumer is falling behind; dropping frames")
                self._has_warned_overflow = True

    def _end_frames(self) -> None:
        # Make room for the end-of-stream marker if the queue is full.
        if self._queue.full():
            self._queue.get_nowait()
        self._queue.put_nowait(None)
