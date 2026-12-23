// Tests the console screen's sign-in lifecycle with a fake host: the load after a failed one
// is a real navigation, only a refused device token forgets the pairing, lost sessions sign
// in again at most once a minute, and one lost while hidden signs in on return.
package io.github.justinv200.glasses.console

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

private val ADDRESS = ConsoleAddress("pc.tail1234.ts.net", 8443)

/** Records what the controller asked for; each login-key call answers with the next reply. */
private class FakeHost(vararg replies: ConsoleReply) : SignInHost {
    private val queue = ArrayDeque(replies.toList())
    var paired: PairedConsole? = PairedConsole(ADDRESS, "dev-token", "phone")
    val pages = mutableListOf<String>()
    val shown = mutableListOf<String>()
    var keyRequests = 0
    override val isBusy = false

    override fun loadPairing() = paired
    override fun forgetPairing() { paired = null }
    override fun askForLoginKey(paired: PairedConsole, then: (ConsoleReply) -> Unit) {
        keyRequests += 1
        then(queue.removeFirst())
    }
    override fun showConnecting() = Unit
    override fun showPage(address: ConsoleAddress, url: String) { pages += url }
    override fun showPairing(words: String) { shown += "pairing: $words" }
    override fun showProblem(words: String, retryWords: String) { shown += "problem: $words" }
    override fun retryAfter(delayMs: Long) = Unit
    override fun cancelRetry() = Unit
}

class SignInControllerTest {
    @Test
    fun theLoadAfterAFailedOneIsARealNavigation() {
        val host = FakeHost(ConsoleReply.LoginKey("a"), ConsoleReply.LoginKey("b"), ConsoleReply.LoginKey("c"))
        val controller = SignInController(host, nowMs = { 0L })
        controller.signIn()
        controller.onPageFailed(ConsoleReply.PageRebuilding)
        controller.signIn()
        controller.signIn() // a later sign-in keeps the page's URL, so it's a hashchange again
        val origin = "https://pc.tail1234.ts.net:8443"
        assertEquals(listOf("$origin/#k=a", "$origin/?r=1#k=b", "$origin/?r=1#k=c"), host.pages)
    }

    @Test
    fun onlyARefusedDeviceTokenForgetsThePairing() {
        val host = FakeHost(ConsoleReply.PhonesFileUnreadable, ConsoleReply.DoorShut, ConsoleReply.NotPaired)
        val controller = SignInController(host, nowMs = { 0L })
        repeat(2) { controller.signIn() }
        assertNotNull(host.paired)
        controller.signIn()
        assertNull(host.paired)
        assertEquals("pairing: ${problemWords(ConsoleReply.NotPaired)}", host.shown.last())
    }

    @Test
    fun lostSessionsSignInAtMostOnceAMinute() {
        var now = 0L
        val host = FakeHost(ConsoleReply.LoginKey("a"), ConsoleReply.LoginKey("b"))
        val controller = SignInController(host, nowMs = { now })
        controller.onSessionLost()
        now = RE_SIGN_IN_GAP_MS - 1
        controller.onSessionLost()
        now = RE_SIGN_IN_GAP_MS
        controller.onSessionLost()
        assertEquals(2, host.keyRequests)
    }

    @Test
    fun aSessionLostWhileHiddenSignsInOnceOnReturn() {
        var now = 0L
        val host = FakeHost(ConsoleReply.LoginKey("a"), ConsoleReply.LoginKey("b"))
        val controller = SignInController(host, nowMs = { now })
        controller.onBackInFront() // nothing lost: no sign-in
        controller.onSessionLostWhileHidden()
        controller.onSessionLostWhileHidden()
        assertEquals(0, host.keyRequests)
        controller.onBackInFront()
        controller.onBackInFront() // the flag went with the first return
        assertEquals(1, host.keyRequests)
        controller.onSessionLostWhileHidden()
        controller.signIn() // the 12 h return's sign-in covers it
        now = RE_SIGN_IN_GAP_MS
        controller.onBackInFront()
        assertEquals(2, host.keyRequests)
    }
}
