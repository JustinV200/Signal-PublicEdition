// The foreground service (type microphone) that keeps the bridge running with the screen
// off: it holds the mic, the hub socket and a partial wake lock until Stop, a refusal or a
// takeover. Started from the visible activity, as Android 14+ requires for mic services.
package io.github.justinv200.glasses.service

import android.Manifest
import android.annotation.SuppressLint
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import io.github.justinv200.glasses.pairing.PairingStore

private const val ACTION_START = "io.github.justinv200.glasses.START"
private const val ACTION_STOP = "io.github.justinv200.glasses.STOP"
private const val WAKE_LOCK_TAG = "phone-app:bridge"

/** Runs one [BridgeSession] at a time. */
class BridgeService : Service() {
    private val mainHandler = Handler(Looper.getMainLooper())
    private lateinit var notification: BridgeNotification
    private var session: BridgeSession? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private val showInNotification: (BridgeSnapshot) -> Unit = { notification.show(it) }

    override fun onCreate() {
        super.onCreate()
        notification = BridgeNotification(this)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) endBridge("Stopped.") else startBridge()
        // Not sticky: Android can't restart a mic service from the background anyway.
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        if (session != null) endBridge("Stopped.")
        super.onDestroy()
    }

    private fun startBridge() {
        if (!enterForeground()) return
        if (session != null) return
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            endBridge("Microphone permission is off. Allow it, then tap Start.")
            return
        }
        val link = PairingStore(this).load()
        if (link == null) {
            endBridge("No pairing link saved. Paste the link from `audiohub phone-link` first.")
            return
        }
        val newSession = BridgeSession(this, link) { ended, reason ->
            // Only if that run is still the current one (not already stopped and restarted).
            mainHandler.post { if (session === ended) endBridge(reason) }
        }
        try {
            newSession.start()
        } catch (error: IllegalStateException) {
            endBridge("Couldn't start: ${error.message}")
            return
        }
        session = newSession
        holdWakeLock()
        BridgeStatus.addListener(showInNotification)
    }

    /**
     * Promote the service to the foreground, as startForegroundService() demands within
     * seconds even if we stop right after.
     *
     * @return False if Android refused; the bridge has then been ended with the reason.
     */
    private fun enterForeground(): Boolean {
        try {
            startForeground(
                NOTIFICATION_ID,
                notification.build(BridgeStatus.current),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE,
            )
            return true
        } catch (error: SecurityException) {
            // Android 14+ refuses a mic service without RECORD_AUDIO, or while the app is in
            // the background. endBridge stops the service at once, which should keep the
            // "startForegroundService without startForeground" crash away; not yet verified
            // on a device.
            endBridge("Android refused to start the mic service: ${error.message}")
        } catch (error: IllegalStateException) {
            // ForegroundServiceStartNotAllowedException (Android 12+) subclasses this: a start
            // from the background. Same handling; the owner taps Start with the app open.
            endBridge("Android refused to start the mic service: ${error.message}")
        }
        return false
    }

    /** Stop the session, show [reason] as the final state and end the service. Main thread. */
    private fun endBridge(reason: String) {
        BridgeStatus.removeListener(showInNotification)
        session?.stop()
        session = null
        wakeLock?.release()
        wakeLock = null
        BridgeStatus.update { BridgeSnapshot(connection = reason) }
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    // No timeout on purpose: the bridge runs until Stop, and endBridge always releases it.
    @SuppressLint("WakelockTimeout")
    private fun holdWakeLock() {
        val power = getSystemService(PowerManager::class.java)
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, WAKE_LOCK_TAG).apply { acquire() }
    }

    companion object {
        /** Start the bridge. Call while the activity is visible. */
        fun start(context: Context) {
            context.startForegroundService(Intent(context, BridgeService::class.java).setAction(ACTION_START))
        }

        /** Stop the bridge. */
        fun stop(context: Context) {
            context.startService(stopIntent(context))
        }

        /** The intent that stops the bridge (also the notification's Stop button). */
        fun stopIntent(context: Context): Intent =
            Intent(context, BridgeService::class.java).setAction(ACTION_STOP)
    }
}
