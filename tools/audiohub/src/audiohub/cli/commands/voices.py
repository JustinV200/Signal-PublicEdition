"""`audiohub voices`: speak a sample in each British male voice, or list every voice as JSON.

Each voice announces its own name first ("This is George."), and the console
shows which config value selects it. `--json` plays nothing: it prints every
voice in the voice file for the console's voice Select.
"""

import argparse
import asyncio
import json
import sys
import zipfile
from typing import TYPE_CHECKING

from audiohub.catalog import list_voices, sample_text
from audiohub.cli.command import Command
from audiohub.config import Settings

if TYPE_CHECKING:
    from audiohub.loop import VoiceOutput

EXIT_OK = 0
EXIT_PLAYBACK_FAILED = 1
EXIT_UNREADABLE = 1


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """`voices` takes `--json`."""
    parser.add_argument(
        "--json",
        action="store_true",
        help="print every voice in the voice file as JSON; plays nothing",
    )


def run(args: argparse.Namespace, settings: Settings) -> int:
    """Play every British male voice in turn, or with --json print the voice list.

    Returns:
        0 when all played (or listed), 1 if the output device failed on any of them
        or the voice file couldn't be read.
    """
    if args.json:
        return _print_catalog()
    # The voice stack loads here, not at module level: every `audiohub`
    # command imports this module through the registry.
    from audiohub.loop import create_voice_output

    return asyncio.run(_play_samples(create_voice_output(settings)))


def _print_catalog() -> int:
    """Print `{"voices": [...], "voices_file_found": bool}` as one JSON line."""
    try:
        voices = list_voices()
    except (OSError, zipfile.BadZipFile) as error:
        print(f"audiohub: error: the voice file couldn't be read: {error}", file=sys.stderr)
        return EXIT_UNREADABLE
    rows = [
        {"id": v.id, "name": v.name, "accent": v.accent, "gender": v.gender} for v in voices or []
    ]
    print(json.dumps({"voices": rows, "voices_file_found": voices is not None}))
    return EXIT_OK


async def _play_samples(voice_output: "VoiceOutput") -> int:
    from audiohub.tts import BRITISH_MALE_VOICES

    is_all_played = True
    for voice in BRITISH_MALE_VOICES:
        print(f'{voice}  (tts.voice = "{voice}")', flush=True)
        is_all_played &= await voice_output.speak(sample_text(voice), voice=voice)
    return EXIT_OK if is_all_played else EXIT_PLAYBACK_FAILED


COMMAND = Command(
    name="voices",
    help="speak a sample in each British male voice, or list every voice with --json",
    add_arguments=add_arguments,
    run=run,
)
