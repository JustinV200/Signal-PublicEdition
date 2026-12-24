// The bridge's connection state, each with the words the UI and notification show.
// Text, never colour, carries the meaning (not everyone sees colour). Wording follows
// page/app.js so the app and the browser page read the same.
package io.github.justinv200.glasses.connection

/** Failed reconnects in a row before the hint to check the PC (page/app.js STALE_LINK_ATTEMPTS). */
const val STALE_LINK_ATTEMPTS = 4
private const val MS_PER_SECOND = 1000.0

/** Where the link to the hub stands. */
sealed interface ConnectionState {
    /** What to tell the owner. */
    val description: String

    /** True when the bridge should stop rather than retry. */
    val isTerminal: Boolean get() = false

    /** Logging in and opening the socket. */
    data object Connecting : ConnectionState {
        override val description get() = "Connecting to the PC..."
    }

    /** The socket is open: streaming. */
    data object Connected : ConnectionState {
        override val description get() = "Connected to the PC. Listening."
    }

    /** The PC couldn't be reached; trying again after [delayMs]. */
    data class Retrying(val delayMs: Long, val failedAttempts: Int) : ConnectionState {
        override val description: String
            get() {
                val seconds = Math.round(delayMs / MS_PER_SECOND)
                val hint = if (failedAttempts >= STALE_LINK_ATTEMPTS) {
                    " Is the PC on, with `audiohub run --phone` running and Tailscale connected?"
                } else {
                    ""
                }
                return "Not connected; retrying in $seconds s.$hint"
            }
    }

    /** The hub answered 403: an old token, or a host or login not allowed. Retrying can't help. */
    data object Refused : ConnectionState {
        override val description get() =
            "The PC refused the pairing link. If the hub restarted, paste the new link " +
                "from `audiohub phone-link`. Otherwise check [phone] allowed_hosts and " +
                "[phone] owner_login."
        override val isTerminal get() = true
    }

    /** Another phone or page took over the hub (close code 4000). */
    data object Replaced : ConnectionState {
        override val description get() =
            "Opened on another phone or page. Tap Start to use this one instead."
        override val isTerminal get() = true
    }
}
