// One Start..Stop run of the bridge: wires the headset route, mic, speech player and hub
// connection together and mirrors their state into BridgeStatus. BridgeService owns it.
package io.github.justinv200.glasses.service

import android.content.Context
import io.github.justinv200.glasses.audio.HeadsetRoute
import io.github.justinv200.glasses.audio.MicStreamer
import io.github.justinv200.glasses.audio.SpeechPlayer
import io.github.justinv200.glasses.connection.ConnectionState
import io.github.justinv200.glasses.connection.HubConnection
import io.github.justinv200.glasses.connection.HubListener
import io.github.justinv200.glasses.pairing.PairingLink
import io.github.justinv200.glasses.protocol.SpeechChunk

/**
 * The parts of one bridge run.
 *
 * @param context For audio routing.
 * @param link The hub to connect to.
 * @param onEnd Called with this session and the reason (on a background thread) when the
 *     run can't go on: the connection was refused or replaced, or the mic died. The service
 *     then ends the session and shows the reason.
 */
class BridgeSession(
    context: Context,
    link: PairingLink,
    private val onEnd: (BridgeSession, String) -> Unit,
) : HubListener {
    private val route = HeadsetRoute(context)
    private val connection = HubConnection(link, this)
    private val player = SpeechPlayer(connection::sendPlayed)
    private val mic = MicStreamer(connection::sendMic, ::showMicFailure)

    // Late callbacks after stop() (a retry already queued, say) must not overwrite the
    // reason the service shows for stopping.
    @Volatile private var isStopped = false

    /**
     * Route audio, then start the player, the connection and the mic.
     *
     * @throws IllegalStateException If the mic can't be opened (everything is undone first).
     */
    fun start() {
        val routeText = route.connect()
        BridgeStatus.update { it.copy(isRunning = true, route = routeText) }
        player.start()
        connection.start()
        try {
            mic.start()
        } catch (error: IllegalStateException) {
            stop()
            throw error
        }
    }

    /** Stop everything and give the audio route back. Main thread. */
    fun stop() {
        isStopped = true
        mic.stop()
        connection.stop()
        player.shutdown()
        route.disconnect()
    }

    override fun onState(state: ConnectionState) {
        if (isStopped) return
        BridgeStatus.update { it.copy(connection = state.description) }
        if (state.isTerminal) onEnd(this, state.description)
    }

    override fun onSpeech(chunk: SpeechChunk) = player.enqueue(chunk)

    override fun onStopSpeech() = player.stop()

    override fun onStatus(label: String, detail: String) {
        if (isStopped) return
        BridgeStatus.update { it.copy(hubLabel = label, hubDetail = detail) }
    }

    // End the run rather than show the failure in the connection line, where the next
    // connection state would overwrite it while the bridge streams nothing.
    private fun showMicFailure(message: String) {
        if (isStopped) return
        onEnd(this, message)
    }
}
