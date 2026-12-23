"""Run `playerctl`, the command-line client of the Linux media controls (MPRIS)."""

import asyncio

from audiohub.music.errors import MusicUnavailable, UnavailableReason

PLAYERCTL = "playerctl"
# A call takes milliseconds; this only guards against a player that hangs.
PLAYERCTL_TIMEOUT_S = 3.0

BACKEND_MISSING_MESSAGE = "I can't control music here: playerctl isn't installed."
NOT_RESPONDING_MESSAGE = "The media controls aren't responding."


async def run_playerctl(*args: str) -> tuple[int, str, str]:
    """Run `playerctl <args>`.

    Returns:
        (exit code, stdout, stderr).

    Raises:
        MusicUnavailable: BACKEND_MISSING if playerctl isn't installed,
            REQUEST_FAILED if it can't be run or doesn't answer in time.
    """
    try:
        process = await asyncio.create_subprocess_exec(
            PLAYERCTL,
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as error:
        reason = UnavailableReason.BACKEND_MISSING
        raise MusicUnavailable(BACKEND_MISSING_MESSAGE, reason) from error
    except OSError as error:
        reason = UnavailableReason.REQUEST_FAILED
        raise MusicUnavailable(NOT_RESPONDING_MESSAGE, reason) from error
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), PLAYERCTL_TIMEOUT_S)
    except TimeoutError as error:
        reason = UnavailableReason.REQUEST_FAILED
        raise MusicUnavailable(NOT_RESPONDING_MESSAGE, reason) from error
    finally:
        # A timeout or a cancelled caller must not leave the process behind.
        if process.returncode is None:
            process.kill()
            await process.wait()
    return process.returncode, stdout.decode(errors="replace"), stderr.decode(errors="replace")
