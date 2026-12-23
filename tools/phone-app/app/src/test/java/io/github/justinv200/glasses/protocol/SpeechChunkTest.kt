// Tests decodeSpeech against the byte layout of audiohub's encode_speech
// (tools/audiohub/src/audiohub/phone/protocol.py: struct "<II" then int16 LE PCM).
package io.github.justinv200.glasses.protocol

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class SpeechChunkTest {
    @Test
    fun decodesHeaderAsUnsignedLittleEndianAndPcmAsInt16() {
        val message = bytes(
            0x01, 0x00, 0x00, 0x80, // id 0x80000001: above Int.MAX_VALUE, must stay positive
            0xC0, 0x5D, 0x00, 0x00, // rate 24000
            0x01, 0x00, 0xFE, 0xFF, // samples 1, -2
        )
        val chunk = decodeSpeech(message)
        assertEquals(0x80000001L, chunk.id)
        assertEquals(24_000, chunk.sampleRate)
        assertArrayEquals(shortArrayOf(1, -2), chunk.samples)

        // A header with no PCM is valid: the page acks it at once.
        val empty = decodeSpeech(bytes(0x07, 0, 0, 0, 0xC0, 0x5D, 0, 0))
        assertEquals(7L, empty.id)
        assertEquals(0, empty.samples.size)
    }

    @Test
    fun rejectsMalformedMessages() {
        val cases = listOf(
            bytes(0x01, 0x00, 0x00), // shorter than the header
            bytes(0x01, 0, 0, 0, 0xC0, 0x5D, 0, 0, 0x01), // half a sample
            bytes(0x01, 0, 0, 0, 0, 0, 0, 0), // rate 0
        )
        for (message in cases) {
            assertThrows(FrameException::class.java) { decodeSpeech(message) }
        }
    }

    private fun bytes(vararg values: Int) = ByteArray(values.size) { values[it].toByte() }
}
