// Tests the reconnect schedule matches page/app.js: 1 s doubling to a 15 s cap, reset on open.
package io.github.justinv200.glasses.connection

import org.junit.Assert.assertEquals
import org.junit.Test

class BackoffTest {
    @Test
    fun doublesToTheCapAndResets() {
        val backoff = Backoff()
        val delays = List(6) { backoff.nextDelayMs() }
        assertEquals(listOf(1_000L, 2_000L, 4_000L, 8_000L, 15_000L, 15_000L), delays)
        assertEquals(6, backoff.failedAttempts)

        backoff.reset()
        assertEquals(1_000L, backoff.nextDelayMs())
        assertEquals(1, backoff.failedAttempts)
    }
}
