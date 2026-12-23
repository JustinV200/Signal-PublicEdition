// The bridge's latest state in words, shared by the service (which writes it) and the
// activity and notification (which show it). One process, so a plain observable singleton.
package io.github.justinv200.glasses.service

import android.os.Handler
import android.os.Looper
import java.util.concurrent.CopyOnWriteArraySet

/**
 * What the UI shows. Every field is text, so nothing relies on colour.
 *
 * @property isRunning Whether the bridge service is running.
 * @property connection The connection state, or why the bridge stopped.
 * @property hubLabel The hub's status label ("listening", "thinking", ...).
 * @property hubDetail The hub's status detail, often the words it heard.
 * @property route Where the mic and speech go.
 */
data class BridgeSnapshot(
    val isRunning: Boolean = false,
    val connection: String = "Not started. Tap Start.",
    val hubLabel: String = "stopped",
    val hubDetail: String = "",
    val route: String = "Not routed yet.",
)

/** The observable [BridgeSnapshot]. Listeners run on the main thread. */
object BridgeStatus {
    private val mainHandler = Handler(Looper.getMainLooper())
    private val listeners = CopyOnWriteArraySet<(BridgeSnapshot) -> Unit>()

    /** The latest snapshot. */
    @Volatile var current = BridgeSnapshot()
        private set

    /** Change the snapshot from any thread; listeners hear about it on the main thread. */
    fun update(change: (BridgeSnapshot) -> BridgeSnapshot) {
        val snapshot = synchronized(this) {
            current = change(current)
            current
        }
        mainHandler.post { listeners.forEach { it(snapshot) } }
    }

    /** Listen for changes, starting with the current snapshot. Main thread only. */
    fun addListener(listener: (BridgeSnapshot) -> Unit) {
        listeners += listener
        listener(current)
    }

    /** Stop listening. Main thread only. */
    fun removeListener(listener: (BridgeSnapshot) -> Unit) {
        listeners -= listener
    }
}
