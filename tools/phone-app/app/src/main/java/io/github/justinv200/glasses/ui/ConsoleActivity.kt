// The app's launcher: the console's phone page in a locked-down WebView, plus the native
// screens for when the page can't show (pairing, and "can't reach the PC"). The device token
// stays here in native code; the page only ever gets a one-time login key in its URL fragment.
// Flow and rules: console/SignInController.kt, webview/WebViewRules.kt.
package io.github.justinv200.glasses.ui

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import io.github.justinv200.glasses.R
import io.github.justinv200.glasses.console.CONNECTING_WORDS
import io.github.justinv200.glasses.console.ConsoleAddress
import io.github.justinv200.glasses.console.ConsoleClient
import io.github.justinv200.glasses.console.ConsoleLink
import io.github.justinv200.glasses.console.ConsoleReply
import io.github.justinv200.glasses.console.ConsoleStore
import io.github.justinv200.glasses.console.PairedConsole
import io.github.justinv200.glasses.console.SignInController
import io.github.justinv200.glasses.console.SignInHost
import io.github.justinv200.glasses.console.problemWords
import io.github.justinv200.glasses.webview.ConsolePageListener
import io.github.justinv200.glasses.webview.ConsoleWebClient
import io.github.justinv200.glasses.webview.WebViewRules
import io.github.justinv200.glasses.webview.loadConsolePage
import io.github.justinv200.glasses.webview.lockDown
import java.util.concurrent.Executors

// Back after this long in the background: sign in again, since the page session has surely
// reached its 12 h max age (the door's PHONE_SESSION_MAX_AGE_S) and the page is signed out.
// Sooner, a live session needs no new key (an unused one would sit in the URL). A dead one
// (revoke, console restart) shows as a 401 or a sign-in ask from the page: in front that signs
// in at once; hidden, it is remembered and signed in on return (both through the minute gate).
private const val RESUME_SIGN_IN_AFTER_MS = 12 * 3_600_000L

/** The console page, pairing, and "can't reach the PC"; sign-in itself is [SignInController]'s. */
class ConsoleActivity : Activity(), ConsolePageListener, SignInHost {
    private lateinit var store: ConsoleStore
    private lateinit var screens: ConsoleScreens
    private val webClient = ConsoleWebClient(this)
    private val client = ConsoleClient()
    private val worker = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())
    private val signInFlow = SignInController(this, SystemClock::elapsedRealtime)
    private val retry = Runnable { signInFlow.signIn() }
    // A link Android opened the app with, held only while the pairing screen shows its host,
    // and used once at most by the owner's tap on Pair (never automatic).
    private var pendingLink: ConsoleLink? = null
    private var busy = false
    override val isBusy get() = busy
    private var hiddenAtMs: Long? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_console)
        padForBarsAndKeyboard(this, findViewById(R.id.console_root))
        store = ConsoleStore(this)
        screens = ConsoleScreens(this)
        lockDown(screens.webView, appVersion(this))
        screens.webView.webViewClient = webClient
        wireButtons()
        // A recreated activity (dark mode switched) must not offer the same link again.
        if (savedInstanceState == null) takeLink(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        takeLink(intent)
    }

    override fun onStart() {
        super.onStart()
        val hiddenForMs = hiddenAtMs?.let { SystemClock.elapsedRealtime() - it }
        hiddenAtMs = null
        when (screens.current) {
            ConsoleScreen.PAIRING -> Unit
            ConsoleScreen.STATUS -> signIn()
            ConsoleScreen.PAGE -> {
                val isLongGone = hiddenForMs != null && hiddenForMs > RESUME_SIGN_IN_AFTER_MS
                if (isLongGone) signIn() else signInFlow.onBackInFront()
            }
        }
    }

    override fun onStop() {
        mainHandler.removeCallbacks(retry)
        hiddenAtMs = SystemClock.elapsedRealtime()
        super.onStop()
    }

    override fun onDestroy() {
        worker.shutdownNow()
        screens.webView.destroy()
        super.onDestroy()
    }

    @Deprecated("Still called at targetSdk 35 without enableOnBackInvokedCallback")
    override fun onBackPressed() {
        val webView = screens.webView
        when {
            // The page pushes a history entry per tab, so back goes to the previous tab first.
            screens.current == ConsoleScreen.PAGE && webView.canGoBack() -> webView.goBack()
            screens.current == ConsoleScreen.PAIRING && store.load() != null -> signIn()
            else -> super.onBackPressed()
        }
    }

    override fun onOpenBridge() {
        startActivity(Intent(this, BridgeActivity::class.java))
    }

    override fun onPageFailed(reply: ConsoleReply) = signInFlow.onPageFailed(reply)

    override fun onSessionLost() {
        // The signed-out page keeps asking every 65 s, even hidden; only a page in front signs
        // in, and an ask while hidden waits for onStart.
        if (screens.current != ConsoleScreen.PAGE) return
        if (hiddenAtMs == null) signInFlow.onSessionLost() else signInFlow.onSessionLostWhileHidden()
    }

    override fun onPageShown() = signInFlow.onPageShown()

    override fun loadPairing(): PairedConsole? = store.load()

    override fun forgetPairing() = store.clear()

    override fun askForLoginKey(paired: PairedConsole, then: (ConsoleReply) -> Unit) =
        runInBackground({ client.loginKey(paired) }, then)

    // Every sign-in screen below leaves or redraws pairing, so a link it named goes too.
    override fun showConnecting() {
        pendingLink = null
        if (screens.current != ConsoleScreen.PAGE) screens.showStatus(CONNECTING_WORDS, "")
    }

    override fun showPage(address: ConsoleAddress, url: String) {
        pendingLink = null
        screens.showPage()
        loadConsolePage(screens.webView, webClient, WebViewRules(address), url)
    }

    override fun showPairing(words: String) {
        pendingLink = null
        screens.showPairing(getString(R.string.console_not_paired), words)
    }

    override fun showProblem(words: String, retryWords: String) {
        pendingLink = null
        screens.showStatus(words, retryWords)
    }

    // Retries only while the app is in front; onStart tries again at once.
    override fun retryAfter(delayMs: Long) {
        if (hiddenAtMs == null) mainHandler.postDelayed(retry, delayMs)
    }

    override fun cancelRetry() = mainHandler.removeCallbacks(retry)

    private fun signIn() {
        pendingLink = null // leaving the pairing screen: its link goes with it
        signInFlow.signIn()
    }

    private fun takeLink(intent: Intent?) {
        val link = intent?.dataString?.let(ConsoleLink::parse) ?: return
        pendingLink = link
        mainHandler.removeCallbacks(retry)
        screens.showPairing(pairingState(), linkReceivedWords(link))
    }

    // The host Pair will use, and a warning when it isn't the PC this phone is paired to.
    private fun linkReceivedWords(link: ConsoleLink): String {
        val pairedHost = store.load()?.address?.host
        val host = link.address.host
        if (pairedHost == null || pairedHost == host) return getString(R.string.console_link_received, host)
        return getString(R.string.console_link_replaces, host, pairedHost)
    }

    private fun pair() {
        if (isBusy) return // a sign-in or pairing is already on its way
        val typed = screens.takeLinkText()
        val link = if (typed.isBlank()) pendingLink else ConsoleLink.parse(typed)
        // Used once: after this tap the screen no longer names its host.
        pendingLink = null
        if (link == null) return screens.setPairingMessage(getString(R.string.console_link_invalid))
        screens.setPairingMessage(getString(R.string.console_pairing, link.address.host))
        runInBackground({ client.pair(link) }) { reply ->
            if (reply is ConsoleReply.Paired) {
                store.save(PairedConsole(link.address, reply.deviceToken, reply.label))
                signIn()
            } else {
                screens.setPairingMessage(problemWords(reply))
            }
        }
    }

    private fun pairingState(): String = store.load()?.let { getString(R.string.console_paired_to, it.address.host) }
        ?: getString(R.string.console_not_paired)

    private fun wireButtons() {
        screens.onClick(R.id.pair_button, ::pair)
        screens.onClick(R.id.try_again_button, signInFlow::tryAgainNow)
        screens.onClick(R.id.tailscale_button) { openTailscale(this) }
        screens.onClick(R.id.pairing_bridge_button, ::onOpenBridge)
        screens.onClick(R.id.status_bridge_button, ::onOpenBridge)
        screens.onClick(R.id.pair_again_button) {
            mainHandler.removeCallbacks(retry)
            pendingLink = null
            screens.showPairing(pairingState(), "")
        }
    }

    // One call at a time on the worker (busy until its result); the result is handled on the main thread.
    private fun runInBackground(call: () -> ConsoleReply, then: (ConsoleReply) -> Unit) {
        busy = true
        worker.execute {
            val reply = call()
            runOnUiThread {
                busy = false
                if (!isDestroyed) then(reply)
            }
        }
    }
}
