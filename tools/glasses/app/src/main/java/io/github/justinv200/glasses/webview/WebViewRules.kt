// The WebView's allow rules, a security boundary: only the paired phone door's https origin
// loads inside, `signal-app://bridge` opens the native bridge screen, `signal-app://signin`
// asks for a fresh sign-in (as a 401 would, through the same gate), other web links go to
// the phone's browser and everything else is blocked. Pure (OkHttp's HttpUrl, no Android
// classes), so the whole table is unit tested.
package io.github.justinv200.glasses.webview

import io.github.justinv200.glasses.console.ConsoleAddress
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** The one link the page uses to open the bridge (console web/src/mobile/voice/appAgent.ts BRIDGE_URL). */
const val BRIDGE_URL = "signal-app://bridge"

/** The signed-out page's ask to be signed in again (console web/src/mobile/voice/appAgent.ts SIGN_IN_URL). */
const val SIGN_IN_URL = "signal-app://signin"

private const val HTTP_UNAUTHORIZED = 401
private const val API_PREFIX = "/api/"

/** What to do with a URL the WebView is asked to load. */
enum class Navigation {
    /** The paired door's own page: load it in the WebView. */
    LOAD_INSIDE,

    /** The page's Voice tab row: open the native bridge screen. */
    OPEN_BRIDGE,

    /** The signed-out page asks to be signed in again: same as a 401 (onSessionLost). */
    SIGN_IN,

    /** Any other web link (a link in Claude's reply): hand it to the phone's browser. */
    OPEN_IN_BROWSER,

    /** Anything else (intent:, file:, javascript:, other app schemes): do nothing. */
    BLOCK,
}

/**
 * The allow rules for one paired door.
 *
 * @param address The paired door; only `https://<host>:<port>` counts as inside.
 */
class WebViewRules(private val address: ConsoleAddress) {

    /**
     * Decide a navigation.
     *
     * @param url The URL as the WebView reports it.
     */
    fun navigationFor(url: String): Navigation {
        // Exact matches only: nothing else under signal-app:// does anything.
        if (url == BRIDGE_URL) return Navigation.OPEN_BRIDGE
        if (url == SIGN_IN_URL) return Navigation.SIGN_IN
        // HttpUrl only parses http and https, so every other scheme is blocked here.
        url.toHttpUrlOrNull() ?: return Navigation.BLOCK
        return if (isInside(url)) Navigation.LOAD_INSIDE else Navigation.OPEN_IN_BROWSER
    }

    /**
     * True only for the paired door's exact https origin (scheme, host and port).
     * Also decides which sub-resource requests may load and where JavaScript runs.
     */
    fun isInside(url: String): Boolean {
        val parsed = url.toHttpUrlOrNull() ?: return false
        return parsed.isHttps && parsed.host == address.host && parsed.port == address.port
    }

    /**
     * True for a sub-resource request the WebView must not make: any http(s) URL outside
     * the paired origin. Other schemes (data:, blob:) never leave the phone.
     */
    fun blocksRequest(url: String): Boolean = url.toHttpUrlOrNull() != null && !isInside(url)

    /**
     * True when an API call on the door answered 401: the page session ended (its 12 h
     * max age, a revoke or a console restart) and the app should sign in again.
     */
    fun isSessionLost(url: String, statusCode: Int): Boolean {
        if (statusCode != HTTP_UNAUTHORIZED || !isInside(url)) return false
        return url.toHttpUrlOrNull()?.encodedPath?.startsWith(API_PREFIX) == true
    }
}
