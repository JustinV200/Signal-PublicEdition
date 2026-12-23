// Where the console's phone door answers: the PC's Tailscale name and its https port (8443
// through `tailscale serve`), and the URLs the app builds on it. The door's own rules:
// tools/console/src/signal_console/phone/config.py (origin, link) and server/remote/guard.py.
package io.github.justinv200.glasses.console

/** The page's login-key fragment, read by the console's `state/session.ts`. */
const val LOGIN_KEY_FRAGMENT = "k="

/** The query that makes a load a real navigation; the door matches on the path only. */
private const val RELOAD_QUERY = "?r="

/**
 * The phone door's https origin.
 *
 * @property host The PC's Tailscale name, e.g. `pc.tail1234.ts.net` (lower case).
 * @property port Its https port, 8443 unless the owner chose another.
 */
data class ConsoleAddress(val host: String, val port: Int) {
    /** The Origin the door demands on every POST; config.py's `origin` always names the port. */
    val origin: String = "https://$host:$port"

    /** An API route on the door, e.g. `apiUrl("/api/remote/pair")`. */
    fun apiUrl(path: String): String = "$origin$path"

    /**
     * The phone page, signed in by its one-time [loginKey] (the page drops the fragment at once).
     *
     * @param reloadMark 0 for `/#k=<key>`; above 0, `/?r=<mark>#k=<key>`. A URL that differs from
     *     the one showing only after `#` is a same-document jump, which never replaces an error
     *     page, so the load after a failed one takes a new mark.
     */
    fun pageUrl(loginKey: String, reloadMark: Int = 0): String {
        val query = if (reloadMark > 0) "$RELOAD_QUERY$reloadMark" else ""
        return "$origin/$query#$LOGIN_KEY_FRAGMENT$loginKey"
    }
}
