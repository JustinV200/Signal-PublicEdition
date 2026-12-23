// Tests how the phone door's answers are read (handlers.py and guard.py statuses, the door's
// own 503s by their X-Console-Problem header, and Serve's 502 with nothing behind it) and
// which screen a login-key answer leads to.
package io.github.justinv200.glasses.console

import org.junit.Assert.assertEquals
import org.junit.Test

class ConsoleRepliesTest {
    private val address = ConsoleAddress("pc.tail1234.ts.net", 8443)

    @Test
    fun readsThePairingReply() {
        val cases = listOf(
            Triple(200, """{"token":"dev-token","label":"phone"}""", ConsoleReply.Paired("dev-token", "phone")),
            Triple(200, """{"label":"phone"}""", ConsoleReply.Odd(200)),
            Triple(200, "<html>", ConsoleReply.Odd(200)),
            Triple(401, """{"error":"that key is wrong, used or expired"}""", ConsoleReply.BadPairingKey),
            Triple(429, "{}", ConsoleReply.LockedOut),
            Triple(403, "{}", ConsoleReply.TurnedAway),
            Triple(502, "", ConsoleReply.DoorShut),
            Triple(500, "", ConsoleReply.Odd(500)),
        )
        for ((code, body, expected) in cases) {
            assertEquals("HTTP $code $body", expected, pairReplyFor(code, body))
        }
    }

    @Test
    fun theDoorsOwn503sAreNotAGatewaysAndNeverUnpair() {
        val cases = listOf(
            Triple(503, DEVICES_UNREADABLE, ConsoleReply.PhonesFileUnreadable),
            Triple(503, PAGE_NOT_BUILT, ConsoleReply.PageRebuilding),
            Triple(503, null, ConsoleReply.DoorShut), // no header: a gateway's 503
            Triple(500, PAGE_NOT_BUILT, ConsoleReply.Odd(500)), // the header counts on a 503 only
        )
        for ((code, problem, expected) in cases) {
            assertEquals("HTTP $code $problem", expected, loginKeyReplyFor(code, "{}", problem))
        }
    }

    @Test
    fun loginKeyRepliesLeadToThePageThePairingScreenOrARetry() {
        val cases = listOf(
            Triple(200, """{"key":"abc"}""", SignInStep.ShowPage("https://pc.tail1234.ts.net:8443/#k=abc")),
            // Revoked or 30 days unused: back to pairing.
            Triple(401, "{}", SignInStep.Pair(problemWords(ConsoleReply.NotPaired))),
            Triple(502, "", SignInStep.Retry(problemWords(ConsoleReply.DoorShut))),
            Triple(429, "{}", SignInStep.Retry(problemWords(ConsoleReply.LockedOut))),
            Triple(200, "{}", SignInStep.Retry(problemWords(ConsoleReply.Odd(200)))),
        )
        for ((code, body, expected) in cases) {
            assertEquals("HTTP $code $body", expected, signInStep(address, loginKeyReplyFor(code, body)))
        }
        // No answer at all is a retry too.
        assertEquals(SignInStep.Retry(problemWords(ConsoleReply.Unreachable)), signInStep(address, ConsoleReply.Unreachable))
    }
}
