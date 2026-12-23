// Tests the played-ack timing rule from page/player.js: ack each chunk ACK_LEAD_S before
// it ends, in order, each once.
package io.github.justinv200.glasses.audio

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AckTrackerTest {
    private val leadFrames = 7_200L // 0.3 s at 24 kHz

    @Test
    fun acksEachChunkLeadFramesBeforeItsEndInOrder() {
        val tracker = AckTracker()
        tracker.add(id = 1, endFrame = 24_000)
        tracker.add(id = 2, endFrame = 48_000)

        assertEquals(emptyList<Long>(), tracker.takeDue(playedFrames = 16_799, leadFrames = leadFrames))
        assertEquals(listOf(1L), tracker.takeDue(playedFrames = 16_800, leadFrames = leadFrames))
        // A late poll releases everything that is due at once, oldest first, once only.
        tracker.add(id = 3, endFrame = 60_000)
        assertEquals(listOf(2L, 3L), tracker.takeDue(playedFrames = 60_000, leadFrames = leadFrames))
        assertTrue(tracker.isEmpty)
    }
}
