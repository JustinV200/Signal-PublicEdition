// Hub -> phone speech: decoding the binary /ws message.
// Matches encode_speech in tools/audiohub/src/audiohub/phone/protocol.py (SPEECH_HEADER
// "<II": uint32 chunk id, uint32 sample rate, little-endian, then int16 mono PCM) and the
// browser's reader in page/player.js play().
package io.github.justinv200.glasses.protocol

import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Bytes in the speech header: uint32 id, then uint32 sample rate. */
const val SPEECH_HEADER_BYTES = 8

// AudioTrack's documented upper limit; Kokoro sends 24 kHz.
private const val MAX_SAMPLE_RATE = 192_000L
/** Masks a Java int read from the wire to its unsigned 32-bit value. */
internal const val UINT32_MASK = 0xFFFF_FFFFL

/**
 * One speech chunk from the hub.
 *
 * @property id Echoed back in the played ack (uint32 on the wire, so a Long here).
 * @property sampleRate The PCM's rate in Hz.
 * @property samples Mono int16 PCM; may be empty, which the page acks at once.
 */
class SpeechChunk(val id: Long, val sampleRate: Int, val samples: ShortArray)

/**
 * Decode one binary message from the hub.
 *
 * @param message The whole binary WebSocket message.
 * @return The chunk.
 * @throws FrameException If it is shorter than the header, the PCM isn't whole int16
 *     samples, or the rate is 0 or above what AudioTrack plays.
 */
fun decodeSpeech(message: ByteArray): SpeechChunk {
    if (message.size < SPEECH_HEADER_BYTES) {
        throw FrameException("speech message is ${message.size} bytes, shorter than its header")
    }
    val pcmBytes = message.size - SPEECH_HEADER_BYTES
    if (pcmBytes % INT16_BYTES != 0) {
        throw FrameException("speech PCM is $pcmBytes bytes, not whole int16 samples")
    }
    val buffer = ByteBuffer.wrap(message).order(ByteOrder.LITTLE_ENDIAN)
    // Read as unsigned 32-bit values.
    val id = buffer.int.toLong() and UINT32_MASK
    val rate = buffer.int.toLong() and UINT32_MASK
    if (rate == 0L || rate > MAX_SAMPLE_RATE) {
        throw FrameException("speech sample rate $rate Hz is out of range")
    }
    val samples = ShortArray(pcmBytes / INT16_BYTES)
    // The short view starts at the buffer's position (after the header) and keeps its byte order.
    buffer.asShortBuffer().get(samples)
    return SpeechChunk(id, rate.toInt(), samples)
}
