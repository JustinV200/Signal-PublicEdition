"""Lists the voices in Kokoro's voice file without loading Kokoro.

`audiohub.tts` imports the speech engine on import, which is slow; the console only
wants the names, so the listing reads the file's zip directory and nothing else.
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from audiohub.config import MODELS_DIR

# The same file as tts.models.VOICES_FILENAME (a test pins them equal); named here because
# importing audiohub.tts loads Kokoro.
VOICES_FILE: Path = MODELS_DIR / "voices-v1.0.bin"
# Kokoro voice ids are "<language><gender>_<name>", e.g. "bm_george".
VOICE_ID = re.compile(r"^([a-z])([a-z])_([a-z0-9]+)$")
ACCENTS = {
    "a": "American English",
    "b": "British English",
    "e": "Spanish",
    "f": "French",
    "h": "Hindi",
    "i": "Italian",
    "j": "Japanese",
    "p": "Brazilian Portuguese",
    "z": "Mandarin Chinese",
}
GENDERS = {"f": "female", "m": "male"}
OTHER_ACCENT = "Other"
# Voice speaks en-gb, so British voices come first, then American, then the rest A-Z.
FIRST_ACCENTS = ("British English", "American English")
SAMPLE_LINE = (
    "Good afternoon. Your build passed, the kettle's on, and there's one new message waiting."
)
# Kokoro names voices "<accent+gender>_<name>", e.g. "bm_george".
_VOICE_NAME_SEPARATOR = "_"
_NPY_SUFFIX = ".npy"


@dataclass(frozen=True)
class VoiceInfo:
    """One voice: its id, the name it announces, its accent, and its gender ("" if unknown)."""

    id: str
    name: str
    accent: str
    gender: str


def spoken_name(voice_id: str) -> str:
    """Turn a Kokoro voice id into the name it announces: "bm_george" -> "George"."""
    return voice_id.split(_VOICE_NAME_SEPARATOR, 1)[-1].capitalize()


def describe(voice_id: str) -> VoiceInfo:
    """A voice's name, accent and gender from its id; unknown letters give "Other" and ""."""
    match = VOICE_ID.match(voice_id)
    language, gender = (match.group(1), match.group(2)) if match else ("", "")
    return VoiceInfo(
        voice_id,
        spoken_name(voice_id),
        ACCENTS.get(language, OTHER_ACCENT),
        GENDERS.get(gender, ""),
    )


def sample_text(voice_id: str) -> str:
    """The line a voice speaks to introduce itself."""
    return f"This is {spoken_name(voice_id)}. {SAMPLE_LINE}"


def _rank(voice: VoiceInfo) -> tuple[int, str, str, str]:
    """Sort key: first accents first, then accent, gender, name."""
    first = (
        FIRST_ACCENTS.index(voice.accent) if voice.accent in FIRST_ACCENTS else len(FIRST_ACCENTS)
    )
    return first, voice.accent, voice.gender, voice.name


def list_voices(path: Path = VOICES_FILE) -> list[VoiceInfo] | None:
    """Every voice in the voices file, sorted; None when the file isn't downloaded.

    Raises:
        OSError: If the file can't be read.
        zipfile.BadZipFile: If it isn't a voice file.
    """
    if not path.is_file():
        return None
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
    stems = (n.removesuffix(_NPY_SUFFIX) for n in names if n.endswith(_NPY_SUFFIX))
    return sorted((describe(s) for s in stems if VOICE_ID.match(s)), key=_rank)
