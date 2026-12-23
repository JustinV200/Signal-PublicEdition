"""The one place that picks the platform's audio-session code for ducking."""

import sys

if sys.platform == "win32":
    from audiohub.audio.ducking.sessions import (
        com_initialized,
        find_sessions,
        list_session_process_names,
    )
else:
    from audiohub.audio.ducking.pulse_sessions import (
        com_initialized,
        find_sessions,
        list_session_process_names,
    )

__all__ = ["com_initialized", "find_sessions", "list_session_process_names"]
