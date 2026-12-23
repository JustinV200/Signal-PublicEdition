// The WebSocket client of audiohub's phone bridge, behaving like page/app.js Session:
// log in, open wss://<host>/ws with the cookie and the page's Origin, stream mic audio,
// pass speech and control messages up, ack played chunks, and reconnect with backoff.
// Server side: tools/audiohub/src/audiohub/phone/server.py, socket_handler.py, link.py.
package io.github.justinv200.glasses.connection

import android.util.Log
import io.github.justinv200.glasses.pairing.PairingLink
import io.github.justinv200.glasses.protocol.FrameException
import io.github.justinv200.glasses.protocol.HubControl
import io.github.justinv200.glasses.protocol.SpeechChunk
import io.github.justinv200.glasses.protocol.decodeSpeech
import io.github.justinv200.glasses.protocol.parseHubControl
import io.github.justinv200.glasses.protocol.playedMessage
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit

private const val TAG = "HubConnection"
private const val NORMAL_CLOSE_CODE = 1000
// page/app.js MAX_BUFFERED_BYTES: mic audio stuck behind a stalled link is dropped, not queued.
private const val MAX_QUEUED_BYTES = 64L * 1024
private const val CONNECT_TIMEOUT_S = 10L
// The hub pings every 10 s (socket_handler.py HEARTBEAT_S); our own pings notice a dead
// link from this side too, e.g. after a network switch with the screen off.
private const val PING_INTERVAL_S = 15L

/** What HubConnection reports. Called on OkHttp or executor threads, never the main thread. */
interface HubListener {
    /** The connection state changed. A terminal state means the connection has stopped. */
    fun onState(state: ConnectionState)

    /** A speech chunk to queue for playback. */
    fun onSpeech(chunk: SpeechChunk)

    /** Cut all speech: the hub said stop, or the socket closed (page/app.js does both). */
    fun onStopSpeech()

    /** The hub's status line changed. */
    fun onStatus(label: String, detail: String)
}

/**
 * One Start..Stop run of the link to the hub.
 *
 * @param link Where to connect and the token to log in with.
 * @param listener Gets state, speech and status.
 */
class HubConnection(private val link: PairingLink, private val listener: HubListener) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(CONNECT_TIMEOUT_S, TimeUnit.SECONDS)
        .readTimeout(CONNECT_TIMEOUT_S, TimeUnit.SECONDS)
        .pingInterval(PING_INTERVAL_S, TimeUnit.SECONDS)
        .build()

    // All state changes run on this one thread, so they never race.
    private val executor = Executors.newSingleThreadScheduledExecutor()
    private val backoff = Backoff()
    // Volatile and set directly by start()/stop(), not posted: a login blocks the executor,
    // and openSocket must see a Stop that came in meanwhile.
    @Volatile private var isActive = false
    private var retry: ScheduledFuture<*>? = null

    // Read from the mic and player threads, so volatile.
    @Volatile private var socket: WebSocket? = null
    @Volatile private var isOpen = false
    // The hub replays its mic state first thing on every socket (link.py attach).
    @Volatile private var isMicOn = true

    /** Start connecting. Call once. */
    fun start() {
        isActive = true
        post { if (isActive) connect() }
    }

    /** Close the socket and stop retrying. The connection can't be restarted. */
    fun stop() {
        isActive = false
        post {
            retry?.cancel(false)
            closeSocket()
            // Let OkHttp's idle threads and pooled connections go now rather than in a minute.
            client.dispatcher.executorService.shutdown()
            client.connectionPool.evictAll()
        }
        executor.shutdown()
    }

    /**
     * Send one mic message, unless the socket isn't open, the hub turned the mic off
     * (half-duplex) or the link is backed up. Any thread.
     */
    fun sendMic(pcm: ByteArray) {
        val current = socket ?: return
        if (!isOpen || !isMicOn || current.queueSize() > MAX_QUEUED_BYTES) return
        current.send(pcm.toByteString())
    }

    /** Ack speech chunk [id] (page/player.js onPlayed). Any thread. */
    fun sendPlayed(id: Long) {
        val current = socket ?: return
        if (isOpen) current.send(playedMessage(id))
    }

    private fun connect() {
        listener.onState(ConnectionState.Connecting)
        when (val result = logIn(client, link)) {
            is LoginResult.LoggedIn -> openSocket(result.cookie)
            LoginResult.Refused -> finish(ConnectionState.Refused)
            is LoginResult.Failed -> {
                Log.i(TAG, "login failed: ${result.reason}")
                scheduleRetry()
            }
        }
    }

    private fun openSocket(cookie: String) {
        if (!isActive) return
        // The hub checks Origin against the page's own origin (auth.py is_same_origin).
        val request = Request.Builder()
            .url(link.socketUrl)
            .header("Cookie", "$COOKIE_NAME=$cookie")
            .header("Origin", link.origin)
            .build()
        val opened = client.newWebSocket(request, SocketListener())
        socket = opened
        // stop() can land between the check above and here; drop the handshake at once so
        // this socket never takes the hub over from another client.
        if (!isActive) closeSocket()
    }

    /** Close the socket: gracefully if it's open, else cancel its handshake. Executor thread. */
    private fun closeSocket() {
        val current = socket ?: return
        // close() on an unopened socket still finishes the handshake (and replaces the hub's
        // other client, close 4000) before closing; cancel() doesn't.
        if (isOpen) current.close(NORMAL_CLOSE_CODE, "stopped") else current.cancel()
        isOpen = false
        socket = null
    }

    /**
     * Like page/app.js closed(): ignore stale sockets, stop speech, then retry or stop.
     * [code] is as for [stateAfterClose].
     */
    private fun closed(closedSocket: WebSocket, code: Int?) {
        if (closedSocket !== socket) return
        socket = null
        isOpen = false
        listener.onStopSpeech()
        if (!isActive) return
        val terminal = stateAfterClose(code)
        if (terminal != null) finish(terminal) else scheduleRetry()
    }

    private fun scheduleRetry() {
        if (!isActive) return
        val delayMs = backoff.nextDelayMs()
        listener.onState(ConnectionState.Retrying(delayMs, backoff.failedAttempts))
        // An explicit Runnable: a bare lambda is ambiguous between schedule's two overloads.
        retry = executor.schedule(Runnable { if (isActive) connect() }, delayMs, TimeUnit.MILLISECONDS)
    }

    private fun finish(state: ConnectionState) {
        isActive = false
        listener.onState(state)
    }

    private fun post(task: () -> Unit) {
        try {
            executor.execute { task() }
        } catch (error: RejectedExecutionException) {
            // After stop(): late OkHttp callbacks have nothing left to change.
            Log.d(TAG, "ignored a callback after stop", error)
        }
    }

    /**
     * OkHttp callbacks for one socket. Open, close and failure hop to the executor before
     * touching state; the message handlers run on OkHttp's thread and only read [socket]
     * and set the volatile [isMicOn], passing everything else straight to the listener.
     */
    private inner class SocketListener : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) = post {
            if (webSocket !== socket) return@post
            isOpen = true
            backoff.reset()
            listener.onState(ConnectionState.Connected)
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            if (webSocket !== socket) return
            try {
                when (val control = parseHubControl(text)) {
                    is HubControl.Mic -> isMicOn = control.isOn
                    HubControl.Stop -> listener.onStopSpeech()
                    is HubControl.Status -> listener.onStatus(control.label, control.detail)
                    null -> Log.d(TAG, "ignored an unknown control message")
                }
            } catch (error: FrameException) {
                Log.w(TAG, "dropped a bad control message", error)
            }
        }

        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            if (webSocket !== socket) return
            try {
                listener.onSpeech(decodeSpeech(bytes.toByteArray()))
            } catch (error: FrameException) {
                Log.w(TAG, "dropped a bad speech message", error)
            }
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            // Answer the hub's close frame, then treat the socket as gone.
            webSocket.close(NORMAL_CLOSE_CODE, null)
            post { closed(webSocket, code) }
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            Log.i(TAG, "socket failed: ${t.message}")
            // A 403 on the handshake means the cookie or Origin was refused (server.py _refuse).
            post { closed(webSocket, response?.code) }
        }
    }
}
