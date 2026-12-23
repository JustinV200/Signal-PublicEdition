// Decides when each queued speech chunk gets its "played" ack, from AudioTrack's play head.
// Same rule as page/player.js: ack ACK_LEAD_S before the chunk ends, so the hub's next
// chunk arrives in time to play right behind it (the hub's echo tail covers the lead).
package io.github.justinv200.glasses.audio

/** page/player.js ACK_LEAD_S. */
const val ACK_LEAD_S = 0.3

/**
 * Chunk ids waiting for their ack, in play order. Plain Kotlin; SpeechPlayer uses it from
 * its one thread only.
 */
class AckTracker {
    private class Pending(val id: Long, val endFrame: Long)

    private val pending = ArrayDeque<Pending>()

    /** True when no chunk waits for an ack. */
    val isEmpty: Boolean get() = pending.isEmpty()

    /**
     * Track a chunk that ends at [endFrame] (frames written to the track so far, including it).
     */
    fun add(id: Long, endFrame: Long) {
        pending.addLast(Pending(id, endFrame))
    }

    /**
     * Take the ids whose ack is due.
     *
     * @param playedFrames Frames the track has played.
     * @param leadFrames Ack this many frames before a chunk's end.
     * @return The due ids, oldest first; they are no longer tracked.
     */
    fun takeDue(playedFrames: Long, leadFrames: Long): List<Long> {
        val due = mutableListOf<Long>()
        while (pending.isNotEmpty() && playedFrames >= pending.first().endFrame - leadFrames) {
            due += pending.removeFirst().id
        }
        return due
    }

    /** Forget every pending chunk without acking it (a stop: the hub already moved on). */
    fun clear() = pending.clear()
}
