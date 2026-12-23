# audio

The phone's side of the voice loop: the glasses as a Bluetooth headset.

Public API:
- `HeadsetRoute(context)`: `connect()` enters `MODE_IN_COMMUNICATION` and routes to the Bluetooth SCO headset (`setCommunicationDevice` on 12+, `startBluetoothSco` on 10-11), or the loudspeaker if there is none; returns the route in words. `disconnect()` restores normal mode.
- `MicStreamer(onChunk, onFailure)`: `start()` / `stop()`. `VOICE_COMMUNICATION` source, 16 kHz mono int16, 1024-sample chunks already packed for the wire. Turns on `VoiceEffects` (echo cancel, noise suppression, gain control), like the browser page's `getUserMedia` constraints.
- `SpeechPlayer(onPlayed)`: `start()`, `enqueue(chunk)`, `stop()`, `shutdown()`. One `AudioTrack` (voice-call usage) on its own thread; acks each chunk `ACK_LEAD_S` (0.3 s) before it ends, as `page/player.js` does. Pads silence only when the play head stalls short of the written audio, so sentences play back to back.
- `AckTracker`: the ack timing rule, plain Kotlin and unit tested.

Depends on: `protocol`, Android media APIs.
