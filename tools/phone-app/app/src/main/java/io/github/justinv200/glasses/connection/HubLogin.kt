// Logs in to the hub with the pairing link's token and returns the session cookie.
// This is the route the browser takes when the owner opens the link: server.py _log_in
// answers `GET /?token=T` with 200 and Set-Cookie audiohub_phone=<HMAC> (auth.py
// COOKIE_NAME), or 403 for a wrong token, a Host outside [phone] allowed_hosts or a login that
// isn't owner_login.
package io.github.justinv200.glasses.connection

import io.github.justinv200.glasses.pairing.PairingLink
import okhttp3.Cookie
import okhttp3.Headers
import okhttp3.HttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException

// Response.isSuccessful's range.
private val HTTP_SUCCESS = 200..299

/** auth.py COOKIE_NAME. */
const val COOKIE_NAME = "audiohub_phone"

/** How a login attempt went. */
sealed interface LoginResult {
    /** Logged in; send [cookie] as `audiohub_phone=<cookie>` on the socket handshake. */
    data class LoggedIn(val cookie: String) : LoginResult

    /** The hub said 403: don't retry with this link. */
    data object Refused : LoginResult

    /** Network trouble, the hub down (Tailscale Serve answers 502) or an odd reply: retry. */
    data class Failed(val reason: String) : LoginResult
}

/**
 * Log in once. Blocks, so call it off the main thread.
 *
 * @param client The HTTP client.
 * @param link The pairing link with the token.
 * @return The result; never throws for network errors.
 */
fun logIn(client: OkHttpClient, link: PairingLink): LoginResult {
    val request = Request.Builder().url(link.loginUrl).get().build()
    return try {
        client.newCall(request).execute().use { response ->
            loginResultFor(response.code, response.headers, link.loginUrl)
        }
    } catch (error: IOException) {
        LoginResult.Failed(error.message ?: error.javaClass.simpleName)
    }
}

/**
 * Read the hub's answer to the login request. Pure, so it is unit tested.
 *
 * @param code The HTTP status.
 * @param headers The response headers (Set-Cookie among them).
 * @param url The login URL, which cookie parsing needs.
 * @return Refused for 403, Failed for any other non-2xx or a 2xx without the cookie,
 *     otherwise LoggedIn with the cookie's value.
 */
fun loginResultFor(code: Int, headers: Headers, url: HttpUrl): LoginResult {
    if (code == HTTP_FORBIDDEN) return LoginResult.Refused
    if (code !in HTTP_SUCCESS) return LoginResult.Failed("HTTP $code")
    val cookie = Cookie.parseAll(url, headers).firstOrNull { it.name == COOKIE_NAME }
        ?: return LoginResult.Failed("the hub sent no session cookie")
    return LoginResult.LoggedIn(cookie.value)
}
