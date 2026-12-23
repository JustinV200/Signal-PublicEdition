"""`jobhunt stop` on Linux, for the console's Stop run: systemd ends everything in the service."""

from jobhunt_tool import paths
from jobhunt_tool.run.log_lines import END_WORDS, SKIP_LINES, STOP_LINE
from jobhunt_tool.run.run_log import RunLog, newest_logs, read_log
from jobhunt_tool.schedule import Runner, run_program, service_is_running

_SERVICE = "signal-jobhunt.service"
# The console waits 40 s; the unit's TimeoutStopSec is 20.
_STOP_TIMEOUT_S = 30.0


def stop_run(run: Runner = run_program) -> tuple[int, str]:
    """(exit code, words): 0 stopped, 1 no run is going, 2 systemd couldn't stop it."""
    if not service_is_running(run):
        return 1, "no run is going"
    _add_stop_line()
    code, _, err = run(["systemctl", "--user", "stop", _SERVICE], _STOP_TIMEOUT_S)
    if code != 0:
        return 2, f"couldn't stop the run: {err.strip()}"
    return 0, "run stopped"


def _add_stop_line() -> None:
    """Written before the stop, so status reads the run as stopped by the owner, not failed."""
    for log in newest_logs(paths.LOGS_DIR):
        text = read_log(log)
        if any(line in text for line in SKIP_LINES):
            continue
        # An end line means the run being stopped has no log of its own yet.
        if END_WORDS not in text:
            RunLog(log).write(STOP_LINE)
        return
