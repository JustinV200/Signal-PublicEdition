// Tests PageLoad: the retry backoff may reset only for a load that finished inside the origin
// with no main-frame failure (regression: it reset on every login key, so a page that kept
// failing to load was retried every second).
package io.github.justinv200.glasses.webview

import org.junit.Assert.assertEquals
import org.junit.Test

class PageLoadTest {
    @Test
    fun reportsOnlyACleanInsideFinishOncePerLoad() {
        val load = PageLoad()
        load.begin()
        load.fail() // e.g. a 404 for mobile.html, or a TLS error
        assertEquals(false, load.finish(isInside = true)) // the error page finishing

        load.begin()
        assertEquals(false, load.finish(isInside = false))
        assertEquals(true, load.finish(isInside = true))
        assertEquals(false, load.finish(isInside = true)) // once per load
    }
}
