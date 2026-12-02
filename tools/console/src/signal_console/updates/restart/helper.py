"""The console's restart helper: wait for the old server to stop, then start a new one.

Started detached by spawn.py, run by path with `python -I helper.py --port N [--sync]`,
so it imports only the stdlib and two stdlib-only console modules: no compiled
package of the console's environment is loaded, so `uv sync` can replace them.
Its output goes to .state/server.log, next to the new server's.
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time

from signal_console.launch import clean_env, spawn_detached
from signal_console.paths import LOOPBACK_HOST, SERVER_LOG_FILE, STATE_DIR, TOOL_ROOT

STOP_TIMEOUT_S = 30.0
POLL_INTERVAL_S = 0.25
CONNECT_TIMEOUT_S = 0.5
# Windows can hold the old process's files a moment after its port closes.
SETTLE_S = 1.0
# Same limit as an update's own post-steps (poststeps/commands.py STEP_TIMEOUT_S).
SYNC_TIMEOUT_S = 15 * 60
KILL_WAIT_S = 10.0


def main(argv: list[str] | None = None) -> int:
    """Restart the console server on `--port`. Returns 1 when the old one never stopped."""
    parser = argparse.ArgumentParser(prog="restart-helper")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--sync", action="store_true", help="uv sync the console first")
    args = parser.parse_args(argv)
    if not _wait_for_port_free(args.port):
        print(f"update restart: the console on port {args.port} didn't stop; not restarting")
        return 1
    time.sleep(SETTLE_S)
    if args.sync:
        _sync_console()
    command = [sys.executable, "-m", "signal_console", "serve", "--port", str(args.port)]
    with (STATE_DIR / SERVER_LOG_FILE).open("ab") as log_file:
        spawn_detached(command, TOOL_ROOT, log_file, clean_env(os.environ))
    print(f"update restart: started the console on port {args.port}", flush=True)
    return 0


def _wait_for_port_free(port: int) -> bool:
    """True once nothing accepts connections on the port, False after STOP_TIMEOUT_S."""
    deadline = time.monotonic() + STOP_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((LOOPBACK_HOST, port), CONNECT_TIMEOUT_S):
                pass
        except OSError:
            return True
        time.sleep(POLL_INTERVAL_S)
    return False


def _sync_console() -> None:
    """`uv sync --frozen` in tools/console; a failure or timeout is logged, the restart goes on."""
    uv = shutil.which("uv")
    if uv is None:
        print("update restart: uv isn't on PATH, so the console's packages weren't synced")
        return
    process = subprocess.Popen([uv, "sync", "--frozen"], cwd=TOOL_ROOT)
    try:
        code = process.wait(timeout=SYNC_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        # Restart anyway so the console comes back.
        print("update restart: uv sync hung and was stopped; run it in tools/console by hand")
        return
    if code != 0:
        print(f"update restart: uv sync failed (exit {code}); run it in tools/console by hand")


def _kill_tree(process: subprocess.Popen[bytes]) -> None:
    """Kill uv and everything it started, with the stdlib only (psutil stays unloaded)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False
        )
    else:
        process.kill()
    try:
        process.wait(timeout=KILL_WAIT_S)
    except subprocess.TimeoutExpired:
        print(f"update restart: uv (pid {process.pid}) didn't exit after the kill")


if __name__ == "__main__":
    sys.exit(main())
