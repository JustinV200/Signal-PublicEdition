// The token link `audiohub phone-link` prints, parsed into the URLs and headers the app needs.
// Link shape: tools/audiohub/src/audiohub/phone/page_links.py (https://<tailscale host>/?token=T).
// The login route and the /ws Origin rule: server.py (_is_token_link, _open_socket) and
// auth.py (is_origin_allowed: https only off localhost; is_same_origin: port included).
package io.github.justinv200.glasses.pairing

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

/** server.py TOKEN_PARAM. */
const val TOKEN_PARAM = "token"

private const val HTTPS_SCHEME = "https"
private const val HTTPS_DEFAULT_PORT = 443
private const val LINK_PREFIX = "https://"

/**
 * A validated pairing link: the hub's https host (and port) plus its per-run token.
 *
 * @property host The PC's Tailscale name, e.g. `pc-name.tail1234.ts.net`.
 * @property port The https port (443 through Tailscale Serve).
 * @property token The secret from the link. Treat like a password.
 */
class PairingLink private constructor(val host: String, val port: Int, val token: String) {

    // "host" or "host:port": what the browser's location.host would be.
    private val authority = if (port == HTTPS_DEFAULT_PORT) host else "$host:$port"

    /** `GET` this to log in: the hub answers with the session cookie (server.py _log_in). */
    val loginUrl: HttpUrl = HttpUrl.Builder()
        .scheme(HTTPS_SCHEME).host(host).port(port).encodedPath("/")
        .addQueryParameter(TOKEN_PARAM, token)
        .build()

    /** The socket URL, as page/app.js builds it: `wss://<host>/ws`. */
    val socketUrl: String = "wss://$authority/ws"

    /** The Origin the hub demands on the handshake: the page's own origin. */
    val origin: String = "https://$authority"

    /** The link as text, to save and parse again. */
    override fun toString(): String = loginUrl.toString()

    companion object {
        /**
         * Find and validate the link in pasted text. Accepts the bare link or a whole
         * line `audiohub phone-link` printed ("phone: on the phone: https://...").
         *
         * @param text What the owner pasted.
         * @return The link, or null if there is no `https://<host>/?token=<non-empty>` in it.
         */
        fun parse(text: String): PairingLink? {
            val start = text.indexOf(LINK_PREFIX)
            if (start < 0) return null
            val candidate = text.substring(start).takeWhile { !it.isWhitespace() }
            val url = candidate.toHttpUrlOrNull() ?: return null
            // The hub only logs in on "/" (server.py _is_token_link).
            if (url.scheme != HTTPS_SCHEME || url.encodedPath != "/") return null
            val token = url.queryParameter(TOKEN_PARAM)
            if (token.isNullOrBlank()) return null
            return PairingLink(url.host, url.port, token)
        }
    }
}
