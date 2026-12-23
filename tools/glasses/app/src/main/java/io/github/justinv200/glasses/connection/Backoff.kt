// Reconnect delays for HubConnection: 1 s doubling to 15 s, reset once a socket opens.
// Same numbers and rule as page/app.js (RECONNECT_FIRST_MS, RECONNECT_MAX_MS, closed()).
package io.github.justinv200.glasses.connection

/** The first reconnect delay (page/app.js RECONNECT_FIRST_MS). */
const val RECONNECT_FIRST_MS = 1_000L

/** The longest reconnect delay (page/app.js RECONNECT_MAX_MS). */
const val RECONNECT_MAX_MS = 15_000L

/**
 * Exponential backoff with a count of failures since the last success.
 * Not thread-safe: HubConnection uses it from its one executor thread.
 */
class Backoff(
    private val firstDelayMs: Long = RECONNECT_FIRST_MS,
    private val maxDelayMs: Long = RECONNECT_MAX_MS,
) {
    private var nextMs = firstDelayMs

    /** Failures since the last [reset]. */
    var failedAttempts = 0
        private set

    /**
     * Record one failure.
     *
     * @return How long to wait before the next attempt.
     */
    fun nextDelayMs(): Long {
        failedAttempts += 1
        val delayMs = nextMs
        nextMs = minOf(nextMs * 2, maxDelayMs)
        return delayMs
    }

    /** A socket opened: start again from the first delay. */
    fun reset() {
        nextMs = firstDelayMs
        failedAttempts = 0
    }
}
