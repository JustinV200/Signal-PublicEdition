// Tests the WebView's allow rules, a security boundary: only the paired door's exact https
// origin loads inside, the one bridge link opens the bridge, the one sign-in link asks for a
// sign-in, web links go to the browser,
// every other scheme is blocked, and only 401s from the door's API count as a lost session.
package io.github.justinv200.glasses.webview

import io.github.justinv200.glasses.console.ConsoleAddress
import org.junit.Assert.assertEquals
import org.junit.Test

class WebViewRulesTest {
    private val rules = WebViewRules(ConsoleAddress("pc.tail1234.ts.net", 8443))

    @Test
    fun decidesEveryNavigation() {
        val cases = mapOf(
            "https://pc.tail1234.ts.net:8443/" to Navigation.LOAD_INSIDE,
            "https://pc.tail1234.ts.net:8443/#k=abc" to Navigation.LOAD_INSIDE,
            "https://PC.tail1234.ts.net:8443/mobile.html" to Navigation.LOAD_INSIDE, // hosts ignore case
            "signal-app://bridge" to Navigation.OPEN_BRIDGE,
            "signal-app://bridge/other" to Navigation.BLOCK,
            "signal-app://settings" to Navigation.BLOCK,
            "signal-app://signin" to Navigation.SIGN_IN,
            "signal-app://signin?next=https://evil.example" to Navigation.BLOCK, // exact match only
            "http://pc.tail1234.ts.net:8443/" to Navigation.OPEN_IN_BROWSER, // never cleartext inside
            "https://pc.tail1234.ts.net/" to Navigation.OPEN_IN_BROWSER, // 443 is audiohub's page
            "https://pc.tail1234.ts.net:8444/" to Navigation.OPEN_IN_BROWSER,
            "https://evil.example/https://pc.tail1234.ts.net:8443/" to Navigation.OPEN_IN_BROWSER,
            "https://github.com/JustinV200/Signal" to Navigation.OPEN_IN_BROWSER,
            "intent://scan/#Intent;scheme=zxing;end" to Navigation.BLOCK,
            "javascript:alert(1)" to Navigation.BLOCK,
            "file:///sdcard/secret.txt" to Navigation.BLOCK,
            "content://contacts/people" to Navigation.BLOCK,
            "mailto:someone@example.com" to Navigation.BLOCK,
        )
        for ((url, expected) in cases) {
            assertEquals(url, expected, rules.navigationFor(url))
        }
    }

    @Test
    fun blocksOutsideSubResourcesOnly() {
        val cases = mapOf(
            "https://pc.tail1234.ts.net:8443/assets/mobile.js" to false,
            "data:image/png;base64,AAAA" to false, // stays on the phone
            "https://cdn.example/tracker.png" to true,
            "http://pc.tail1234.ts.net:8443/assets/mobile.js" to true,
        )
        for ((url, expected) in cases) {
            assertEquals(url, expected, rules.blocksRequest(url))
        }
    }

    @Test
    fun onlyTheDoorsApi401sMeanTheSessionIsLost() {
        val cases = listOf(
            Triple("https://pc.tail1234.ts.net:8443/api/events", 401, true),
            Triple("https://pc.tail1234.ts.net:8443/api/state", 403, false),
            Triple("https://pc.tail1234.ts.net:8443/assets/x.js", 401, false),
            Triple("https://elsewhere.example/api/state", 401, false),
        )
        for ((url, code, expected) in cases) {
            assertEquals("$url $code", expected, rules.isSessionLost(url, code))
        }
    }
}
