// The console screen's sign-in lifecycle, taken out of ConsoleActivity so it is unit tested:
// ask for a login key, follow the answer (load the page, back to pairing, or retry with a
// backoff), let a lost page session sign in again at most once a minute, and make the load
// after a failed one a real navigation. Plain Kotlin; the activity supplies the screens and
// the background call through SignInHost.
package io.github.justinv200.glasses.console

import io.github.justinv200.glasses.connection.Backoff

/** At most one automatic sign-in a minute after the page's API calls get 401s. */
const val RE_SIGN_IN_GAP_MS = 60_000L

/** What the sign-in needs from the activity. Every call is on the main thread. */
interface SignInHost {
    /** True while a sign-in or pairing call is on its way (one at a time). */
    val isBusy: Boolean

    /** The paired console, or null when this phone isn't paired. */
    fun loadPairing(): PairedConsole?

    /** Forget the pairing: the PC refused the device token. */
    fun forgetPairing()

    /** Ask for a login key off the main thread, then call [then] on it with the reply. */
    fun askForLoginKey(paired: PairedConsole, then: (ConsoleReply) -> Unit)

    /** Show "Connecting to the PC…", unless the page is already showing. */
    fun showConnecting()

    /** Show the page and load [url] (the page with its login key) under [address]'s rules. */
    fun showPage(address: ConsoleAddress, url: String)

    /** Show the pairing screen with [words] ("" for none). */
    fun showPairing(words: String)

    /** Show the "can't reach the PC" screen: [words], and [retryWords] for the next try. */
    fun showProblem(words: String, retryWords: String)

    /** Call [SignInController.signIn] after [delayMs] (only while the app is in front). */
    fun retryAfter(delayMs: Long)

    /** Drop the pending [retryAfter], if any. */
    fun cancelRetry()
}

/**
 * Drives sign-in for one console screen. Not thread-safe: main thread only.
 *
 * @param host The activity's side.
 * @param nowMs Monotonic milliseconds (SystemClock.elapsedRealtime; tests pass a fake).
 * @param backoff The retry delays (1 s doubling to 15 s), reset once the page has really loaded.
 */
class SignInController(
    private val host: SignInHost,
    private val nowMs: () -> Long,
    private val backoff: Backoff = Backoff(),
) {
    private val reSignInGate = ReSignInGate(RE_SIGN_IN_GAP_MS)
    // The `?r=` mark of the page URL now showing (0: none), and whether its last load failed.
    private var reloadMark = 0
    private var hasLoadFailed = false
    // A session lost while the app was hidden, waiting for [onBackInFront].
    private var isLossPending = false

    /** Ask for a login key and follow the answer (pairing screen when not paired). */
    fun signIn() {
        isLossPending = false // this sign-in covers a loss noted while hidden
        host.cancelRetry()
        val paired = host.loadPairing() ?: return host.showPairing("")
        if (host.isBusy) return
        host.showConnecting()
        host.askForLoginKey(paired) { reply -> follow(paired, reply) }
    }

    /** The owner tapped Try again: start the backoff over and sign in now. */
    fun tryAgainNow() {
        backoff.reset()
        signIn()
    }

    /** The page itself couldn't load; [reply] says why. */
    fun onPageFailed(reply: ConsoleReply) {
        hasLoadFailed = true
        showProblem(problemWords(reply))
    }

    /** A 401 from the page's API, or the signed-out page's sign-in link. */
    fun onSessionLost() {
        // A 401 during a sign-in already on its way doesn't spend the minute.
        if (!host.isBusy && reSignInGate.tryPass(nowMs())) signIn()
    }

    /** A lost session while the app is hidden: remembered, and signed in on [onBackInFront]. */
    fun onSessionLostWhileHidden() {
        isLossPending = true
    }

    /** The page is in front again: a session lost while hidden signs in now (same minute gate). */
    fun onBackInFront() {
        if (!isLossPending) return
        isLossPending = false
        onSessionLost()
    }

    /** The page finished loading with no main-frame failure. */
    fun onPageShown() = backoff.reset()

    private fun follow(paired: PairedConsole, reply: ConsoleReply) {
        // After a failure the error page sits at the old URL, and a URL differing only after
        // `#` would just jump within it, so that load gets a new `?r=` mark.
        val mark = if (hasLoadFailed) reloadMark + 1 else reloadMark
        when (val step = signInStep(paired.address, reply, mark)) {
            is SignInStep.ShowPage -> {
                reloadMark = mark
                hasLoadFailed = false
                // The backoff resets in onPageShown, once the page has really loaded. A page at
                // the same URL gets only the new #k= fragment: a signed-out page redeems it on
                // hashchange; a signed-in page ignores it and the key expires in 60 s unused.
                host.showPage(paired.address, step.url)
            }
            is SignInStep.Pair -> {
                host.forgetPairing()
                host.showPairing(step.words)
            }
            is SignInStep.Retry -> showProblem(step.words)
        }
    }

    private fun showProblem(words: String) {
        val delayMs = backoff.nextDelayMs()
        host.showProblem(words, retryWords(delayMs))
        host.cancelRetry()
        host.retryAfter(delayMs)
    }
}
