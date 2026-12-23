"""Ask the running voice hub to speak a voice's sample line (the Audio hub page's Preview).

audiohub's kernel server takes {"token", "command": "preview", "voice": "<id>"} and answers
{"ok": true} once it has queued the sample (it plays after any speech in progress). It never
raises here: a stopped or old hub is words for the button to show, not an error.
"""

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from signal_console.hub.ipc_line import exchange_line
from signal_console.paths import HUB_PORT, HUB_TOKEN_PATH

logger = logging.getLogger(__name__)

VOICE_ID = re.compile(r"^[a-z]{2}_[a-z0-9]{1,30}$")
PREVIEW_COMMAND = "preview"
# An older hub answers an unknown command with this; its words then say to restart Voice.
OLD_HUB_MARK = "command request must be"
NOT_RUNNING_WORDS = "Voice isn't running, so nothing played. Start voice, then press Preview again."
NO_ANSWER_WORDS = "Voice didn't answer, so nothing played. Try Preview again in a moment."
OLD_HUB_WORDS = (
    "This Voice is too old to preview voices."
    " Stop voice, then Start voice, and press Preview again."
)
PLAYING_WORDS = "Playing {voice} through Voice. If Voice is talking, it plays right after."


@dataclass(frozen=True)
class PreviewOutcome:
    """Whether the hub took the preview, and the words to show the owner."""

    ok: bool
    words: str


def check_voice_id(value: object) -> str:
    """The voice id, checked.

    Raises:
        ValueError: "pick a voice from the list" when it isn't a Kokoro-style id.
    """
    if not isinstance(value, str) or not VOICE_ID.match(value):
        raise ValueError("pick a voice from the list")
    return value


def request_hub_preview(
    voice: str, token_path: Path = HUB_TOKEN_PATH, port: int = HUB_PORT
) -> PreviewOutcome:
    """Ask the running hub to speak its sample line in `voice`; never raises."""
    try:
        token = token_path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        logger.info("voice preview: the hub has no token file")
        return PreviewOutcome(False, NOT_RUNNING_WORDS)
    except (OSError, UnicodeDecodeError) as error:
        logger.info("voice preview: couldn't read the hub token: %r", error)
        return PreviewOutcome(False, NO_ANSWER_WORDS)
    try:
        reply = exchange_line(port, {"token": token, "command": PREVIEW_COMMAND, "voice": voice})
    except ConnectionRefusedError:
        logger.info("voice preview: nothing is listening on the hub port")
        return PreviewOutcome(False, NOT_RUNNING_WORDS)
    except OSError as error:
        logger.info("voice preview: the hub didn't answer: %r", error)
        return PreviewOutcome(False, NO_ANSWER_WORDS)
    return _outcome(reply, voice)


def _outcome(reply: bytes, voice: str) -> PreviewOutcome:
    """The owner's words for the hub's reply line."""
    try:
        data = json.loads(reply)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        logger.info("voice preview: unreadable reply %r", reply[:200])
        return PreviewOutcome(False, NO_ANSWER_WORDS)
    if data.get("ok") is True:
        return PreviewOutcome(True, PLAYING_WORDS.format(voice=voice))
    error = str(data.get("error", "no reason given"))
    logger.info("voice hub refused the preview: %s", error)
    if OLD_HUB_MARK in error:
        return PreviewOutcome(False, OLD_HUB_WORDS)
    return PreviewOutcome(False, f"Voice refused the preview: {error}. Nothing played.")
