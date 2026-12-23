// Turns on the platform's echo canceller, noise suppressor and gain control for a mic
// session, matching the browser page's getUserMedia constraints (page/app.js: echoCancellation,
// noiseSuppression, autoGainControl). Echo cancelling matters with barge-in on: the mic stays
// open while the hub's speech plays into the same headset.
package io.github.justinv200.glasses.audio

import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AudioEffect
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor

/** The effects attached to one AudioRecord session. Some phones lack some; those are skipped. */
class VoiceEffects private constructor(private val effects: List<AudioEffect>) {

    /** Release every effect. Call when the recording stops. */
    fun release() = effects.forEach(AudioEffect::release)

    companion object {
        /**
         * Attach and enable whatever the phone offers.
         *
         * @param audioSessionId The AudioRecord's session.
         */
        fun attach(audioSessionId: Int): VoiceEffects {
            val effects = listOfNotNull(
                if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(audioSessionId) else null,
                if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(audioSessionId) else null,
                if (AutomaticGainControl.isAvailable()) AutomaticGainControl.create(audioSessionId) else null,
            )
            effects.forEach { it.setEnabled(true) }
            return VoiceEffects(effects)
        }
    }
}
