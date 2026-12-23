// Tests ConsoleLink.parse against the link `console phone pair` prints (access.py pair_link,
// config.py link): only a `*.ts.net` https link with a token_urlsafe `#pair=` key is accepted.
package io.github.justinv200.glasses.console

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ConsoleLinkTest {
    @Test
    fun parsesTheLinkInsideATextMessage() {
        val link = ConsoleLink.parse("Pair: https://pc.tail1234.ts.net:8443/#pair=Ab_-9z \nthanks")!!
        assertEquals("Ab_-9z", link.pairKey)
        assertEquals(ConsoleAddress("pc.tail1234.ts.net", 8443), link.address)
        assertEquals("https://pc.tail1234.ts.net:8443", link.address.origin)
        assertEquals("https://pc.tail1234.ts.net:8443/#k=key", link.address.pageUrl("key"))
    }

    @Test
    fun rejectsLinksThatArentAConsolePairingLink() {
        val cases = listOf(
            "hello",
            "http://pc.tail1234.ts.net:8443/#pair=abc", // not https
            "https://pc.example.com:8443/#pair=abc", // not a tailnet name: the key must stay private
            "https://pc.tail1234.ts.net.example.com/#pair=abc",
            "https://pc.tail1234.ts.net:8443/#k=abc", // a browser preview link, not pairing
            "https://pc.tail1234.ts.net:8443/#pair=", // no key
            "https://pc.tail1234.ts.net:8443/#pair=a%20b", // not token_urlsafe
            "https://pc.tail1234.ts.net:8443/x#pair=abc", // pairing links are on "/"
            "https://pc.tail1234.ts.net:8443/?token=abc", // audiohub's link
        )
        for (text in cases) {
            assertNull(text, ConsoleLink.parse(text))
        }
    }
}
