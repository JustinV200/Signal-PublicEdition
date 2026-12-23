"""`AppSession` and `SessionVolume`: what Ducker works on, on every platform.

`sessions.py` (Windows) and `pulse_sessions.py` (Linux) produce these.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class SessionVolume(Protocol):
    """The part of pycaw's ISimpleAudioVolume that Ducker uses.

    A Linux control also has a `balance` attribute (see stream_volumes.py).
    """

    def GetMasterVolume(self) -> float: ...  # noqa: N802 - COM method name

    def SetMasterVolume(self, level: float, event_context: Any) -> None: ...  # noqa: N802


@dataclass(frozen=True)
class AppSession:
    """One app's audio session (on Windows, on one endpoint).

    `app_id` names the app without a process id, so it survives restarts;
    several sessions can share it. On Windows it is the session identifier,
    on Linux the process name. `stream_id` tells the app's streams apart while
    they live ('' if unknown): the session instance identifier on Windows, the
    sink input's index on Linux.
    """

    app_id: str
    process_name: str
    process_id: int
    volume: SessionVolume
    stream_id: str = ""
