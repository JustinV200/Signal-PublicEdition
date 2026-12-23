// Tests encodeMicPcm against what audiohub's decode_mic_pcm accepts:
// int16 little-endian, 1 to MAX_MIC_BYTES bytes.
package io.github.justinv200.glasses.protocol

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class MicPcmTest {
    @Test
    fun packsOnlyCountSamplesLittleEndian() {
        val encoded = encodeMicPcm(shortArrayOf(0x0102, -1, 99), count = 2)
        assertArrayEquals(byteArrayOf(0x02, 0x01, -1, -1), encoded)
    }

    @Test
    fun refusesEmptyOrOversizedChunks() {
        // Exactly the hub's cap is fine; one sample more is not.
        assertEquals(MAX_MIC_BYTES, encodeMicPcm(ShortArray(MAX_MIC_BYTES / INT16_BYTES)).size)
        val oversized = ShortArray(MAX_MIC_BYTES / INT16_BYTES + 1)
        for ((samples, count) in listOf(ShortArray(4) to 0, oversized to oversized.size)) {
            assertThrows(IllegalArgumentException::class.java) { encodeMicPcm(samples, count) }
        }
    }
}
