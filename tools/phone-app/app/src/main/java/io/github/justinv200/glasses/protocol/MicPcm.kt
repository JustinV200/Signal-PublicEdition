// Phone -> hub mic audio: the binary /ws message format.
// audiohub's decode_mic_pcm (tools/audiohub/src/audiohub/phone/protocol.py) accepts
// little-endian int16 mono at 16 kHz, 1 to MAX_MIC_BYTES bytes, even length. The browser
// page (page/mic-worklet.js) sends 1024-sample chunks; this app does the same.
package io.github.justinv200.glasses.protocol

import java.nio.ByteBuffer
import java.nio.ByteOrder

/** The hub's Whisper and VAD expect this rate. */
const val MIC_SAMPLE_RATE = 16_000

/** Samples per mic message: 64 ms at 16 kHz, as page/mic-worklet.js CHUNK_SAMPLES. */
const val MIC_CHUNK_SAMPLES = 1024

/** The hub refuses mic messages longer than this (protocol.py MAX_MIC_BYTES). */
const val MAX_MIC_BYTES = 32 * 1024

/** Bytes per int16 sample. */
const val INT16_BYTES = 2

/**
 * Pack mic samples into one binary /ws message.
 *
 * @param samples Mono int16 samples at [MIC_SAMPLE_RATE].
 * @param count How many of [samples], from the start, to send.
 * @return The samples as little-endian int16 bytes.
 * @throws IllegalArgumentException If [count] is 0 or the message would pass [MAX_MIC_BYTES].
 */
fun encodeMicPcm(samples: ShortArray, count: Int = samples.size): ByteArray {
    require(count in 1..minOf(samples.size, MAX_MIC_BYTES / INT16_BYTES)) {
        "mic chunk must be 1 to ${MAX_MIC_BYTES / INT16_BYTES} samples, got $count"
    }
    val bytes = ByteArray(count * INT16_BYTES)
    // Explicit byte order: the wire is little-endian whatever the CPU is.
    ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().put(samples, 0, count)
    return bytes
}
