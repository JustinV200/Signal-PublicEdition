// Tests the two decisions that end or keep a connection: how a login reply is read
// (server.py _log_in / _refuse, auth.py COOKIE_NAME) and what a socket close means
// (link.py REPLACED_CLOSE_CODE, a 403 handshake, anything else).
package io.github.justinv200.glasses.connection

import okhttp3.Headers
import okhttp3.Headers.Companion.headersOf
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ConnectionRulesTest {
    private val loginUrl = "https://pc.ts.net/?token=t".toHttpUrl()
    // The cookie as aiohttp sets it: HttpOnly, Secure, SameSite=Strict, path /.
    private val sessionCookie = headersOf(
        "Set-Cookie", "audiohub_phone=abc123; HttpOnly; Path=/; SameSite=Strict; Secure",
    )

    @Test
    fun readsTheLoginReply() {
        val cases = listOf<Triple<Int, Headers, (LoginResult) -> Boolean>>(
            Triple(200, sessionCookie, { it == LoginResult.LoggedIn("abc123") }),
            Triple(200, headersOf("Set-Cookie", "other=x"), { it is LoginResult.Failed }),
            Triple(403, sessionCookie, { it == LoginResult.Refused }),
            // Tailscale Serve answers 502 while the hub is down: retry, don't stop.
            Triple(502, sessionCookie, { it is LoginResult.Failed }),
        )
        for ((code, headers, isExpected) in cases) {
            val result = loginResultFor(code, headers, loginUrl)
            assertTrue("HTTP $code gave $result", isExpected(result))
        }
    }

    @Test
    fun onlyReplacedAndRefusedClosesStopTheBridge() {
        val cases = mapOf(
            4000 to ConnectionState.Replaced,
            403 to ConnectionState.Refused,
            1001 to null, // the hub is stopping
            1008 to null, // a protocol violation
            null to null, // a network failure
        )
        for ((code, expected) in cases) {
            assertEquals("close $code", expected, stateAfterClose(code))
        }
    }
}
