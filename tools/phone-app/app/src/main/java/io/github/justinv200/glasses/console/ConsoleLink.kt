// The pairing link `console phone pair` prints, `https://<pc>.<tailnet>.ts.net:8443/#pair=<key>`,
// found in pasted or texted text and validated before the app sends its key anywhere.
// Link shape: tools/console/src/signal_console/server/remote/access.py (pair_link) and
// phone/config.py (link, and the lower-case `*.ts.net` host rule).
package io.github.justinv200.glasses.console

import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

private const val LINK_PREFIX = "https://"
private const val PAIR_FRAGMENT = "pair="
private const val TAILNET_SUFFIX = ".ts.net"

/**
 * A validated pairing link.
 *
 * @property address The phone door it pairs with.
 * @property pairKey The one-time, 10-minute pairing key. Treat like a password.
 */
class ConsoleLink private constructor(val address: ConsoleAddress, val pairKey: String) {

    companion object {
        /**
         * Find and validate the link in pasted text: the bare link, or a whole line or
         * text message around it.
         *
         * @param text What the owner pasted, or the link Android opened the app with.
         * @return The link, or null unless it is `https://<name>.ts.net[:port]/#pair=<key>`.
         */
        fun parse(text: String): ConsoleLink? {
            val start = text.indexOf(LINK_PREFIX)
            if (start < 0) return null
            val candidate = text.substring(start).takeWhile { !it.isWhitespace() }
            val url = candidate.toHttpUrlOrNull() ?: return null
            // Only a tailnet name: the key must never go to a public host.
            if (!url.host.endsWith(TAILNET_SUFFIX) || url.encodedPath != "/") return null
            val fragment = url.fragment ?: return null
            if (!fragment.startsWith(PAIR_FRAGMENT)) return null
            val key = fragment.removePrefix(PAIR_FRAGMENT)
            // Keys are token_urlsafe: anything else is a mangled paste.
            if (key.isEmpty() || !key.all(::isUrlSafe)) return null
            return ConsoleLink(ConsoleAddress(url.host, url.port), key)
        }
    }
}

// Python's secrets.token_urlsafe alphabet: ASCII letters, digits, '-' and '_'.
private fun isUrlSafe(char: Char): Boolean =
    char in 'a'..'z' || char in 'A'..'Z' || char in '0'..'9' || char == '-' || char == '_'
