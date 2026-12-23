// Routes the call-style audio (mic in, speech out) to the Bluetooth headset (the glasses).
// The glasses' mic is only reachable over HFP/SCO, which needs MODE_IN_COMMUNICATION plus
// setCommunicationDevice (Android 12+) or startBluetoothSco (Android 10 and 11). With no
// headset, speech goes to the loudspeaker instead of the quiet earpiece.
package io.github.justinv200.glasses.audio

import android.annotation.TargetApi
import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build

/** Holds the communication route for one bridge run. */
class HeadsetRoute(context: Context) {
    private val audioManager = context.getSystemService(AudioManager::class.java)

    /**
     * Enter communication mode and pick the headset.
     *
     * @return The route in words, for the UI (never colour alone).
     */
    fun connect(): String {
        audioManager.mode = AudioManager.MODE_IN_COMMUNICATION
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) routeModern() else routeLegacy()
    }

    /** Give the route back: no communication device, normal mode. */
    fun disconnect() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            audioManager.clearCommunicationDevice()
        } else {
            disconnectLegacy()
        }
        audioManager.mode = AudioManager.MODE_NORMAL
    }

    @TargetApi(Build.VERSION_CODES.S) // Only called on 12+ (see connect).
    private fun routeModern(): String {
        val devices = audioManager.availableCommunicationDevices
        val headset = devices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
        if (headset != null && audioManager.setCommunicationDevice(headset)) {
            return "Bluetooth headset: ${headset.productName}"
        }
        devices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
            ?.let(audioManager::setCommunicationDevice)
        return "No Bluetooth headset found: using the phone's mic and loudspeaker."
    }

    @Suppress("DEPRECATION") // The only SCO API before Android 12.
    private fun routeLegacy(): String {
        val headset = audioManager.getDevices(AudioManager.GET_DEVICES_INPUTS)
            .firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
        if (headset == null || !audioManager.isBluetoothScoAvailableOffCall) {
            audioManager.isSpeakerphoneOn = true
            return "No Bluetooth headset found: using the phone's mic and loudspeaker."
        }
        // SCO comes up asynchronously, a second or so after this.
        audioManager.startBluetoothSco()
        audioManager.isBluetoothScoOn = true
        return "Bluetooth headset: ${headset.productName}"
    }

    @Suppress("DEPRECATION")
    private fun disconnectLegacy() {
        audioManager.isBluetoothScoOn = false
        audioManager.stopBluetoothSco()
        audioManager.isSpeakerphoneOn = false
    }
}
