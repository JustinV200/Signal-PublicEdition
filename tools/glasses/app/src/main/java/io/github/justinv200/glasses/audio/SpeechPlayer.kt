// Plays the hub's speech chunks gaplessly on the communication route (the glasses) and acks
// each one ACK_LEAD_S before it ends, like page/player.js. stop() cuts everything queued or
// playing without acking it. One thread owns the AudioTrack, so nothing races on it: the
// other threads only enqueue chunks and bump the stop generation.
package io.github.justinv200.glasses.audio

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.SystemClock
import android.util.Log
import io.github.justinv200.glasses.protocol.SpeechChunk
import io.github.justinv200.glasses.protocol.UINT32_MASK
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

private const val TAG = "SpeechPlayer"
// How often the idle thread checks for acks and stops.
private const val POLL_MS = 20L
// Write in 20 ms slices so a stop takes effect quickly.
private const val SLICES_PER_SECOND = 50
// Extra time a rate change waits beyond the queued audio before giving up on it.
private const val DRAIN_MARGIN_MS = 1_000L
private const val MS_PER_SECOND = 1_000L
// Longest shutdown() waits for the thread: one slice or silence write, with room to spare.
private const val JOIN_TIMEOUT_MS = 1_000L
// A play head this still, with audio unplayed, means the track is holding back a part-filled
// buffer. Well above the ~20 ms between head updates, so steady playback never trips it.
private const val STALL_MS = 100L

/**
 * The speech queue for one bridge run.
 *
 * @param onPlayed Gets each chunk's id when it has (nearly) played, on the player thread.
 */
class SpeechPlayer(private val onPlayed: (Long) -> Unit) {
    private class Queued(val chunk: SpeechChunk, val generation: Int)

    private val queue = LinkedBlockingQueue<Queued>()
    // Bumped by stop(); chunks queued under an older generation are dropped.
    private val generation = AtomicInteger(0)
    @Volatile private var isRunning = false
    private var thread: Thread? = null

    // Owned by the player thread only.
    private val acks = AckTracker()
    private var track: AudioTrack? = null
    private var trackRate = 0
    private var writtenFrames = 0L
    private var isTailPadded = true
    // The play head as last seen, and when it last moved (for padTailIfStalled).
    private var headFrames = 0L
    private var headMovedAtMs = 0L
    private var handledGeneration = 0

    /** Start the player thread. */
    fun start() {
        isRunning = true
        thread = Thread(::playLoop, "speech").apply { start() }
    }

    /** Queue a chunk behind any playing. Any thread. */
    fun enqueue(chunk: SpeechChunk) {
        queue.put(Queued(chunk, generation.get()))
    }

    /** Cut everything playing or queued, without acking it. Any thread. */
    fun stop() {
        generation.incrementAndGet()
        queue.clear()
    }

    /** Stop and end the player thread, releasing the track. */
    fun shutdown() {
        isRunning = false
        stop()
        thread?.interrupt()
        thread?.join(JOIN_TIMEOUT_MS)
        thread = null
    }

    private fun playLoop() {
        try {
            while (isRunning) {
                applyStop()
                fireDueAcks()
                val next = queue.poll(POLL_MS, TimeUnit.MILLISECONDS)
                if (next == null) {
                    padTailIfStalled()
                } else if (next.generation == generation.get()) {
                    play(next.chunk)
                }
            }
        } catch (error: InterruptedException) {
            // shutdown() interrupts a waiting poll or drain; the finally block cleans up.
            Log.d(TAG, "player thread stopped", error)
        } finally {
            releaseTrack()
        }
    }

    private fun isStopRequested() = generation.get() != handledGeneration

    private fun applyStop() {
        if (!isStopRequested()) return
        handledGeneration = generation.get()
        releaseTrack()
    }

    private fun play(chunk: SpeechChunk) {
        val samples = chunk.samples
        if (samples.isEmpty()) {
            // An empty chunk is acked at once, as page/player.js does.
            onPlayed(chunk.id)
            return
        }
        // A chunk that can't play is dropped unacked; the hub's ack deadline (speaker.py
        // ACK_DEADLINE_MARGIN_S) then fails that play instead of waiting forever.
        val current = trackFor(chunk.sampleRate) ?: return
        writtenFrames += samples.size
        acks.add(chunk.id, writtenFrames)
        isTailPadded = false
        headMovedAtMs = SystemClock.elapsedRealtime()
        val sliceFrames = chunk.sampleRate / SLICES_PER_SECOND
        var offset = 0
        while (offset < samples.size && !isStopRequested()) {
            val count = minOf(sliceFrames, samples.size - offset)
            val written = current.write(samples, offset, count, AudioTrack.WRITE_BLOCKING)
            if (written <= 0) {
                // Its frames never reach the track, so its ack would never come; start over.
                Log.e(TAG, "speech write failed with $written; dropping queued speech")
                releaseTrack()
                return
            }
            offset += written
            fireDueAcks()
        }
    }

    /** The track for [rate], letting audio at another rate finish first. Null if it can't open. */
    private fun trackFor(rate: Int): AudioTrack? {
        val existing = track
        if (existing != null && trackRate == rate) return existing
        if (existing != null) drain(existing)
        releaseTrack()
        return try {
            createTrack(rate)
        } catch (error: RuntimeException) {
            // IllegalArgumentException or UnsupportedOperationException from the builder.
            Log.e(TAG, "can't play speech at $rate Hz; dropping it", error)
            null
        }
    }

    private fun createTrack(rate: Int): AudioTrack {
        val minBytes = AudioTrack.getMinBufferSize(
            rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT,
        )
        require(minBytes > 0) { "no buffer size for $rate Hz (error $minBytes)" }
        // Voice-call usage keeps playback on the communication route (the SCO headset).
        val attributes = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        val format = AudioFormat.Builder()
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setSampleRate(rate)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .build()
        val newTrack = AudioTrack.Builder()
            .setAudioAttributes(attributes)
            .setAudioFormat(format)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .setBufferSizeInBytes(minBytes)
            .build()
        newTrack.play()
        track = newTrack
        trackRate = rate
        return newTrack
    }

    /** Wait (bounded) until everything written to [current] has played and been acked. */
    private fun drain(current: AudioTrack) {
        padTail()
        val remainingMs = (writtenFrames - playedFrames(current)) * MS_PER_SECOND / trackRate
        val deadline = System.currentTimeMillis() + remainingMs + DRAIN_MARGIN_MS
        while (!acks.isEmpty && !isStopRequested() && System.currentTimeMillis() < deadline) {
            Thread.sleep(POLL_MS)
            fireDueAcks()
        }
    }

    /**
     * Pad the tail once the play head stops short of the written audio. A stream track may
     * hold back a part-filled buffer (a short first chunk, or a sentence's last few ms), and
     * then that chunk's ack never fires. Padding as soon as the queue runs dry would put a
     * buffer of silence between sentences instead, since the hub sends the next chunk only
     * after the ack.
     */
    private fun padTailIfStalled() {
        val current = track ?: return
        if (isTailPadded) return
        val played = playedFrames(current)
        val now = SystemClock.elapsedRealtime()
        if (played != headFrames) {
            headFrames = played
            headMovedAtMs = now
            return
        }
        if (played < writtenFrames && now - headMovedAtMs >= STALL_MS) padTail()
    }

    /** Push one buffer of silence so the last real samples leave the track's buffer and play. */
    private fun padTail() {
        val current = track ?: return
        if (isTailPadded) return
        isTailPadded = true
        val silence = ShortArray(current.bufferSizeInFrames)
        val written = current.write(silence, 0, silence.size, AudioTrack.WRITE_BLOCKING)
        if (written > 0) writtenFrames += written
    }

    private fun fireDueAcks() {
        val current = track ?: return
        val leadFrames = (ACK_LEAD_S * trackRate).toLong()
        acks.takeDue(playedFrames(current), leadFrames).forEach(onPlayed)
    }

    // getPlaybackHeadPosition is an unsigned 32-bit frame count (wraps after ~24 h at 24 kHz).
    private fun playedFrames(current: AudioTrack): Long =
        current.playbackHeadPosition.toLong() and UINT32_MASK

    /** Cut and release the track, forgetting its unacked chunks (they were stopped). */
    private fun releaseTrack() {
        acks.clear()
        val current = track ?: return
        current.pause()
        current.flush()
        current.release()
        track = null
        trackRate = 0
        writtenFrames = 0
        isTailPadded = true
        headFrames = 0
    }
}
