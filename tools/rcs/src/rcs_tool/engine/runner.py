"""Engine: runs the pinned gmcli on rcs's store, read-only except on the send path.

Every run re-checks the engine's hash, passes `--store`, and forces
`--read-only=true` (gmcli's default, stated anyway so a later default change
can't open the send path). Only `engine/send.py` asks for `writable=True`,
which passes `--read-only=false` on that one command line. The flag is a
per-process cobra flag in gmcli (cmd/root.go), so a writable run leaves no
state that makes other runs writable. Callers put user text after `--` (or in
a `--flag=value` item), so an id or text can never be read as a flag. Windows
get no console window.
"""

import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Any

from rcs_tool.config import NO_WINDOW, EngineSettings, StatePaths
from rcs_tool.engine.errors import EngineError, EngineErrorKind, classify_failure
from rcs_tool.engine.integrity import verify_engine

READ_ONLY_FLAG = "--read-only=true"
WRITABLE_FLAG = "--read-only=false"


class Engine:
    """Runs gmcli for queries, the interactive pairing, and the long-running sync."""

    def __init__(self, settings: EngineSettings, paths: StatePaths) -> None:
        """Args: settings: command, hash and timeout; paths: where the store is."""
        self._settings = settings
        self._paths = paths

    def argv(
        self, args: Sequence[str], json_output: bool = False, writable: bool = False
    ) -> list[str]:
        """The full command line for `args`, after checking the engine's hash.

        Args:
            args: The gmcli subcommand and its arguments.
            json_output: Add the global `--json` flag.
            writable: Pass `--read-only=false` instead (the send path only).

        Returns:
            The argv, with --store and the read-only flag before `args`.

        Raises:
            EngineError: MISSING or HASH_MISMATCH.
        """
        verify_engine(Path(self._settings.command[-1]), self._settings.sha256)
        flags = ["--store", str(self._paths.store), WRITABLE_FLAG if writable else READ_ONLY_FLAG]
        if json_output:
            flags.append("--json")
        return [*self._settings.command, *flags, *args]

    def run_json(
        self, args: Sequence[str], json_on_failure: bool = False, writable: bool = False
    ) -> Any:
        """Run a query with --json and parse its stdout.

        Args:
            args: The gmcli subcommand and its arguments.
            json_on_failure: Accept a nonzero exit that still printed JSON (`doctor`
                exits 1 when it reports issues).
            writable: Pass `--read-only=false` (the send path only).

        Returns:
            The parsed JSON.

        Raises:
            EngineError: The run failed, timed out, or printed no valid JSON.
        """
        argv = self.argv(args, json_output=True, writable=writable)
        try:
            completed = subprocess.run(
                argv,
                capture_output=True,
                timeout=self._settings.timeout_s,
                check=False,
                creationflags=NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            raise EngineError(EngineErrorKind.TIMEOUT) from None
        except OSError:
            raise EngineError(EngineErrorKind.MISSING) from None
        stdout = completed.stdout.decode("utf-8", errors="replace")
        if completed.returncode != 0 and not json_on_failure:
            stderr = completed.stderr.decode("utf-8", errors="replace")
            raise EngineError(classify_failure(completed.returncode, stderr))
        try:
            return json.loads(stdout)
        except ValueError:
            raise EngineError(EngineErrorKind.BAD_OUTPUT) from None

    def run_attached(self, args: Sequence[str], timeout_s: float) -> int:
        """Run gmcli on this console (for `auth` and the first sync, which the owner watches).

        Args:
            args: The gmcli subcommand and its arguments.
            timeout_s: The most it may take.

        Returns:
            gmcli's exit code.

        Raises:
            EngineError: MISSING, HASH_MISMATCH or TIMEOUT.
        """
        argv = self.argv(args)
        try:
            return subprocess.run(argv, timeout=timeout_s, check=False).returncode
        except subprocess.TimeoutExpired:
            raise EngineError(EngineErrorKind.TIMEOUT) from None
        except OSError:
            raise EngineError(EngineErrorKind.MISSING) from None

    def start_sync(
        self, log_file: IO[bytes], popen_kwargs: Mapping[str, Any] | None = None
    ) -> subprocess.Popen:
        """Start `gmcli sync --follow` in the background.

        Args:
            log_file: Where its stdout and stderr go (inside the owner-only store).
            popen_kwargs: Extra Popen arguments (the daemon's child guard).

        Returns:
            The running process.

        Raises:
            EngineError: MISSING or HASH_MISMATCH.
        """
        argv = self.argv(["sync", "--follow"])
        try:
            return subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW,
                **(popen_kwargs or {}),
            )
        except OSError:
            raise EngineError(EngineErrorKind.MISSING) from None
