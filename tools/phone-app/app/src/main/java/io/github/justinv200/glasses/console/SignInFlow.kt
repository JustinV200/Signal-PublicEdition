// The sign-in decisions ConsoleActivity follows: which screen a login-key reply leads to, and
// how often a lost page session may trigger a fresh sign-in. Pure, so it is unit tested.
// Flow: device token -> POST /api/remote/login-key -> {key} -> load https://<host>:8443/#k=<key>,
// and the page redeems the key itself (tools/console/web/src/state/session.ts).
package io.github.justinv200.glasses.console

/** What the app shows after a sign-in attempt. */
sealed interface SignInStep {
    /** Load [url] (the page with its login key) in the WebView. */
    data class ShowPage(val url: String) : SignInStep

    /** Forget the pairing and show the pairing screen with [words]. */
    data class Pair(val words: String) : SignInStep

    /** Show the "can't reach the PC" screen with [words] and try again after a backoff. */
    data class Retry(val words: String) : SignInStep
}

/**
 * The step after asking for a login key.
 *
 * @param address The paired phone door.
 * @param reply What [ConsoleClient.loginKey] returned.
 * @param reloadMark The page URL's reload mark ([ConsoleAddress.pageUrl]).
 */
fun signInStep(address: ConsoleAddress, reply: ConsoleReply, reloadMark: Int = 0): SignInStep = when (reply) {
    is ConsoleReply.LoginKey -> SignInStep.ShowPage(address.pageUrl(reply.key, reloadMark))
    ConsoleReply.NotPaired -> SignInStep.Pair(problemWords(reply))
    else -> SignInStep.Retry(problemWords(reply))
}

/**
 * Lets an automatic re-sign-in through at most once per [minGapMs], so a page that keeps
 * getting 401s can't loop the app into the door's 5-wrong-keys lockout.
 * Not thread-safe: used on the main thread only.
 *
 * @param minGapMs The least time between two automatic sign-ins.
 */
class ReSignInGate(private val minGapMs: Long) {
    private var lastPassedMs: Long? = null

    /**
     * @param nowMs Monotonic milliseconds (SystemClock.elapsedRealtime).
     * @return True (and counted) if a sign-in may run now.
     */
    fun tryPass(nowMs: Long): Boolean {
        val last = lastPassedMs
        if (last != null && nowMs - last < minGapMs) return false
        lastPassedMs = nowMs
        return true
    }
}
