"""The hardware group's tool pages: Audio hub, Whiteboard, Sleep mode and Fleet.

Each provider module defines `PROVIDER` (see `tool_pages.discovery`): `audiohub`,
`whiteboard`, `sleepmode` and `fleet`. The group's public API is `HardwareActivity`, which `serve`
registers on the event hub beside the frame's recorder, and `AUDIOHUB_PROVIDER`, which the
audiohub route uses.
"""

from signal_console.server.tool_pages.hardware._activity import HardwareActivity
from signal_console.server.tool_pages.hardware.audiohub import PROVIDER as AUDIOHUB_PROVIDER

__all__ = ["AUDIOHUB_PROVIDER", "HardwareActivity"]
