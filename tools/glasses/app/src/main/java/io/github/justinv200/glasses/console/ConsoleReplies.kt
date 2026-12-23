// Reads the phone door's answers into what the app does next. Pure, so it is unit tested.
// The door's statuses: tools/console/src/signal_console/server/remote/handlers.py (200 with
// {token,label} or {key}; 401 for a bad key or device token) and guard.py (403 for the wrong
// Host, Tailscale login or Origin; 429 during the lockout). The door's own 503s name their
// cause in PROBLEM_HEADER (guard.py door_trouble, mobile_static.py), so they are never read as
// Serve's: `tailscale serve` answers 502 while nothing listens behind it (the door is shut or
// the console is down) [unverified].
package io.github.justinv200.glasses.console

import org.json.JSONException
import org.json.JSONObject

private const val HTTP_OK = 200
private const val HTTP_UNAUTHORIZED = 401
private const val HTTP_FORBIDDEN = 403
private const val HTTP_TOO_MANY = 429
private const val HTTP_UNAVAILABLE = 503
// Serve's answers with no listener behind it, and a proxy's gateway errors.
private val GATEWAY_ERRORS = setOf(502, 503, 504)

/** server/remote/guard.py PROBLEM_HEADER: set on the door's own 503s only. */
const val PROBLEM_HEADER = "X-Console-Problem"

/** guard.py PAGE_NOT_BUILT: mobile.html is missing (being rebuilt, or never built). */
const val PAGE_NOT_BUILT = "page-not-built"

/** guard.py DEVICES_UNREADABLE: the PC can't read its paired phones' file just now. */
const val DEVICES_UNREADABLE = "devices-unreadable"

/** One answer from the phone door, or the reason there was none. */
sealed interface ConsoleReply {
    /** Paired: keep [deviceToken] (shown this once) under [label]. */
    data class Paired(val deviceToken: String, val label: String) : ConsoleReply

    /** A one-time, 60 s login key for the page. */
    data class LoginKey(val key: String) : ConsoleReply

    /** The device token was refused: revoked, or unused for 30 days. */
    data object NotPaired : ConsoleReply

    /** The pairing key was wrong, used or past its 10 minutes. */
    data object BadPairingKey : ConsoleReply

    /** Too many wrong keys: sign-in is locked for 10 minutes. */
    data object LockedOut : ConsoleReply

    /** The guard refused the request (Host, Tailscale login or Origin). */
    data object TurnedAway : ConsoleReply

    /** The PC answered, but nothing listens behind `tailscale serve`. */
    data object DoorShut : ConsoleReply

    /** The door is up, but its phone page is being rebuilt (or was never built). */
    data object PageRebuilding : ConsoleReply

    /** The door couldn't read its paired phones' file; no pairing changed (a paired phone stays paired). */
    data object PhonesFileUnreadable : ConsoleReply

    /** No answer at all: Tailscale off on the phone, or the PC off or asleep. */
    data object Unreachable : ConsoleReply

    /** The page's https certificate wasn't valid, so nothing was loaded. */
    data object BadCertificate : ConsoleReply

    /** Any other answer. */
    data class Odd(val code: Int) : ConsoleReply
}

/**
 * Read the answer to `POST /api/remote/pair`.
 *
 * @param code The HTTP status.
 * @param body The response body.
 * @param problem The [PROBLEM_HEADER] value, or null when there was none.
 * @return Paired for 200 with a token and label, BadPairingKey for 401, else [problemForStatus].
 */
fun pairReplyFor(code: Int, body: String, problem: String? = null): ConsoleReply = when (code) {
    HTTP_OK -> {
        val json = jsonOrNull(body)
        val token = json?.opt("token") as? String
        val label = json?.opt("label") as? String
        if (token.isNullOrEmpty() || label == null) ConsoleReply.Odd(code) else ConsoleReply.Paired(token, label)
    }
    HTTP_UNAUTHORIZED -> ConsoleReply.BadPairingKey
    else -> problemForStatus(code, problem)
}

/**
 * Read the answer to `POST /api/remote/login-key`.
 *
 * @param code The HTTP status.
 * @param body The response body.
 * @param problem The [PROBLEM_HEADER] value, or null when there was none.
 * @return LoginKey for 200 with a key, NotPaired for 401, else [problemForStatus].
 */
fun loginKeyReplyFor(code: Int, body: String, problem: String? = null): ConsoleReply = when (code) {
    HTTP_OK -> {
        val key = jsonOrNull(body)?.opt("key") as? String
        if (key.isNullOrEmpty()) ConsoleReply.Odd(code) else ConsoleReply.LoginKey(key)
    }
    HTTP_UNAUTHORIZED -> ConsoleReply.NotPaired
    else -> problemForStatus(code, problem)
}

/**
 * What a failing status means on any door request (also the page itself loading).
 *
 * @param code The HTTP status.
 * @param problem The [PROBLEM_HEADER] value, or null when there was none.
 * @return PageRebuilding or PhonesFileUnreadable for the door's own 503s, else LockedOut,
 *     TurnedAway, DoorShut, or Odd for anything else.
 */
fun problemForStatus(code: Int, problem: String? = null): ConsoleReply = when {
    code == HTTP_UNAVAILABLE && problem == PAGE_NOT_BUILT -> ConsoleReply.PageRebuilding
    code == HTTP_UNAVAILABLE && problem == DEVICES_UNREADABLE -> ConsoleReply.PhonesFileUnreadable
    code == HTTP_TOO_MANY -> ConsoleReply.LockedOut
    code == HTTP_FORBIDDEN -> ConsoleReply.TurnedAway
    code in GATEWAY_ERRORS -> ConsoleReply.DoorShut
    else -> ConsoleReply.Odd(code)
}

private fun jsonOrNull(body: String): JSONObject? = try {
    JSONObject(body)
} catch (error: JSONException) {
    null // not JSON: the caller reads it as an odd answer
}
