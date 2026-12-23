// Tests PairingLink against the link page_links.py prints and the checks server.py and
// auth.py make: login on "/" with ?token=, https only, Origin equal to the page's origin.
package io.github.justinv200.glasses.pairing

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

class PairingLinkTest {
    @Test
    fun parsesThePrintedPhoneLine() {
        val link = PairingLink.parse("phone: on the phone: https://pc-name.tail1234.ts.net/?token=Ab_-9z \n")
        assertNotNull(link)
        link!!
        assertEquals("Ab_-9z", link.token)
        assertEquals("https://pc-name.tail1234.ts.net/?token=Ab_-9z", link.loginUrl.toString())
        assertEquals("wss://pc-name.tail1234.ts.net/ws", link.socketUrl)
        // No port: Tailscale Serve answers on 443, and is_same_origin treats it as the default.
        assertEquals("https://pc-name.tail1234.ts.net", link.origin)
        // Round-trips through the saved text.
        assertEquals(link.loginUrl, PairingLink.parse(link.toString())!!.loginUrl)
    }

    @Test
    fun keepsANonDefaultPortInOriginAndSocket() {
        val link = PairingLink.parse("https://pc.ts.net:8443/?token=t")!!
        assertEquals("https://pc.ts.net:8443", link.origin)
        assertEquals("wss://pc.ts.net:8443/ws", link.socketUrl)
    }

    @Test
    fun rejectsLinksTheHubWouldRefuse() {
        val cases = listOf(
            "hello",
            "http://127.0.0.1:8781/?token=abc", // the PC-only link: the phone needs https
            "https://pc.ts.net/", // no token
            "https://pc.ts.net/?token=", // empty token
            "https://pc.ts.net/ws?token=abc", // login only happens on "/"
        )
        for (text in cases) {
            assertNull(text, PairingLink.parse(text))
        }
    }
}
