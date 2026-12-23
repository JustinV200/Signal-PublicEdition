// Decides when a console page load really succeeded, so ConsoleActivity resets its retry
// backoff only then (not when a login key arrives: the page itself can still 404, 403,
// 5xx or fail TLS, and resetting early would retry every second). Pure, so it is unit tested.
package io.github.justinv200.glasses.webview

/**
 * One page load's outcome. Not thread-safe: WebViewClient calls it on the main thread.
 */
class PageLoad {
    private var hasFailed = false
    private var isReported = false

    /** A new load of the console page begins (loadConsolePage). */
    fun begin() {
        hasFailed = false
        isReported = false
    }

    /** The main frame of this load failed (network, HTTP status or TLS). */
    fun fail() {
        hasFailed = true
    }

    /**
     * The WebView finished a page.
     *
     * @param isInside Whether it is the paired origin.
     * @return True the first time this load finishes inside the origin with no main-frame failure.
     */
    fun finish(isInside: Boolean): Boolean {
        if (!isInside || hasFailed || isReported) return false
        isReported = true
        return true
    }
}
