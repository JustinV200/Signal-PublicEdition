// Captures the mic (the glasses, once HeadsetRoute has routed it) at 16 kHz mono int16 and
// hands each 1024-sample chunk, already packed for the wire, to a callback on its own thread.
// The browser page low-passes and downsamples in mic-worklet.js; here AudioRecord gives
// 16 kHz directly.
package io.github.justinv200.glasses.audio

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Log
import io.github.justinv200.glasses.protocol.INT16_BYTES
import io.github.justinv200.glasses.protocol.MIC_CHUNK_SAMPLES
import io.github.justinv200.glasses.protocol.MIC_SAMPLE_RATE
import io.github.justinv200.glasses.protocol.encodeMicPcm

private const val TAG = "MicStreamer"
// Longest stop() waits for the thread; a read ends within one 64 ms chunk once stopped.
private const val JOIN_TIMEOUT_MS = 1_000L
// A few chunks of slack so a busy moment doesn't overflow the record buffer.
private const val BUFFER_CHUNKS = 4

/**
 * One capture run.
 *
 * @param onChunk Gets each chunk as little-endian int16 bytes, on the capture thread.
 * @param onFailure Told, on the capture thread, if capture dies mid-run.
 */
class MicStreamer(
    private val onChunk: (ByteArray) -> Unit,
    private val onFailure: (String) -> Unit,
) {
    private var record: AudioRecord? = null
    private var effects: VoiceEffects? = null
    private var thread: Thread? = null
    @Volatile private var isRunning = false

    /**
     * Open the mic and start the capture thread. The caller must hold RECORD_AUDIO
     * (BridgeService checks before starting).
     *
     * @throws IllegalStateException If the mic can't be opened.
     */
    @SuppressLint("MissingPermission")
    fun start() {
        val minBytes = AudioRecord.getMinBufferSize(
            MIC_SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
        )
        check(minBytes > 0) { "the phone can't record 16 kHz mono (error $minBytes)" }
        // VOICE_COMMUNICATION: the call-style source that uses the SCO headset mic.
        val newRecord = AudioRecord(
            MediaRecorder.AudioSource.VOICE_COMMUNICATION,
            MIC_SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            maxOf(minBytes, MIC_CHUNK_SAMPLES * INT16_BYTES * BUFFER_CHUNKS),
        )
        if (newRecord.state != AudioRecord.STATE_INITIALIZED) {
            newRecord.release()
            throw IllegalStateException("couldn't open the microphone")
        }
        record = newRecord
        effects = VoiceEffects.attach(newRecord.audioSessionId)
        newRecord.startRecording()
        isRunning = true
        thread = Thread({ captureLoop(newRecord) }, "mic").apply { start() }
    }

    /** Stop capturing and release the mic. Safe to call twice. */
    fun stop() {
        isRunning = false
        // stop() makes a blocking read return, so the thread can finish.
        record?.stop()
        thread?.join(JOIN_TIMEOUT_MS)
        thread = null
        effects?.release()
        effects = null
        record?.release()
        record = null
    }

    private fun captureLoop(source: AudioRecord) {
        val samples = ShortArray(MIC_CHUNK_SAMPLES)
        while (isRunning) {
            val count = source.read(samples, 0, samples.size, AudioRecord.READ_BLOCKING)
            if (count > 0) {
                onChunk(encodeMicPcm(samples, count))
            } else if (count < 0 && isRunning) {
                // A read cut short by stop() isn't a failure; anything else is.
                Log.e(TAG, "mic read failed with error $count")
                onFailure("The microphone stopped (error $count). Tap Stop, then Start.")
                return
            }
        }
    }
}
