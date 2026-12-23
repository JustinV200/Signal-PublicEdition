"""Public API of signal_console.agents.bridge: the daemon's agent events, streamed to the pages.

`AgentBridge` follows the sessions daemon's event stream and publishes it on
the console's SSE feed; `ViewerPresence` reports whether a page is open.
"""

from signal_console.agents.bridge.bridge import AgentBridge, EventSink
from signal_console.agents.bridge.live_view import LiveView
from signal_console.agents.bridge.presence import ViewerPresence
from signal_console.agents.bridge.translate import without_model_path

__all__ = ["AgentBridge", "EventSink", "LiveView", "ViewerPresence", "without_model_path"]
