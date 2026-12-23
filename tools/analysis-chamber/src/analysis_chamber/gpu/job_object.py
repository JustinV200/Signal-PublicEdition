"""KillOnCloseJob for this OS: a Windows job object, or a POSIX process group.

Part of analysis_chamber.gpu. Both classes share one interface: popen_kwargs() (extra Popen
arguments), process_id(child), add(id) and close(); closing kills every added process.
"""

import sys

if sys.platform == "win32":
    from analysis_chamber.gpu.job_windows import KillOnCloseJob
else:
    from analysis_chamber.gpu.job_posix import KillOnCloseJob

__all__ = ["KillOnCloseJob"]
