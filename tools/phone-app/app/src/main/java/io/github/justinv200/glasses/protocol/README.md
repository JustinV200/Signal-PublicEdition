# protocol

Plain-Kotlin codec for audiohub's phone bridge `/ws` messages. No Android calls, so it runs in JVM unit tests. The source of truth is `tools/audiohub/src/audiohub/phone/protocol.py`; keep this in step with it.

| Direction | Type | Here |
|---|---|---|
| phone to hub | binary: int16 LE mono 16 kHz, 1 B to 32 KiB, even | `encodeMicPcm` |
| phone to hub | text: `{"type":"played","id":N}` | `playedMessage` |
| hub to phone | binary: `<uint32 id><uint32 rate>` LE, then int16 LE PCM | `decodeSpeech` -> `SpeechChunk` |
| hub to phone | text: `mic`, `stop`, `status` | `parseHubControl` -> `HubControl` |

Public API: the functions above, `SpeechChunk`, `HubControl`, `FrameException`, and the constants `MIC_SAMPLE_RATE`, `MIC_CHUNK_SAMPLES`, `MAX_MIC_BYTES`, `INT16_BYTES`, `SPEECH_HEADER_BYTES`.

Depends on: `org.json` (part of Android; a test dependency for JVM tests).
