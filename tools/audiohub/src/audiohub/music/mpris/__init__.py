"""Public API of audiohub.music.mpris: the Linux media controls music backend.

The rest of audiohub.music imports MPRIS features from here only.
"""

from audiohub.music.mpris.controller import MprisController

__all__ = ["MprisController"]
