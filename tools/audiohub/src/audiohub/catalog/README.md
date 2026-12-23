# audiohub.catalog

Lists the voices in Kokoro's voice file (`models/voices-v1.0.bin`) by reading the zip's file names. It is its own package because `audiohub.tts` loads Kokoro on import, and a listing must stay cheap.

## Public API

- `list_voices(path=VOICES_FILE) -> list[VoiceInfo] | None`: every voice, British first, then American, then the rest A-Z. `None` when the file isn't downloaded; raises `OSError` or `zipfile.BadZipFile` for one that can't be read.
- `describe(voice_id) -> VoiceInfo` (`id`, `name`, `accent`, `gender`; gender is `""` when unknown, accent `"Other"`).
- `spoken_name(voice_id)`, `sample_text(voice_id)`, `SAMPLE_LINE`: the line a voice speaks to introduce itself (used by `audiohub voices` and the hub's preview).
- `VOICES_FILE`: the voice file's path.

Depends on `audiohub.config` only. Used by `audiohub voices --json` (the console's voice Select) and the conversation's preview.
