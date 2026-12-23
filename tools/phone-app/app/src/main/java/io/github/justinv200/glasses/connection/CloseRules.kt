// What a closed or refused hub socket means: stop for good, or reconnect.
// Pure, so the rule is unit tested apart from OkHttp. Sources: link.py REPLACED_CLOSE_CODE
// (another phone took over, page/app.js stops) and server.py _refuse (403 on the handshake).
package io.github.justinv200.glasses.connection

/** The hub's 403: a wrong or old token, a bad cookie or Origin, or a Host not allowed. */
internal const val HTTP_FORBIDDEN = 403

/** link.py REPLACED_CLOSE_CODE: a newer phone or page took over this hub. */
internal const val REPLACED_CLOSE_CODE = 4000

/**
 * The terminal state for a socket that ended with [code], or null to reconnect.
 *
 * @param code The hub's close code, the HTTP status of a failed handshake (403 can't be a
 *     close code, so the two never clash), or null for a network failure.
 * @return [ConnectionState.Replaced] for 4000, [ConnectionState.Refused] for 403, else null.
 */
fun stateAfterClose(code: Int?): ConnectionState? = when (code) {
    REPLACED_CLOSE_CODE -> ConnectionState.Replaced
    HTTP_FORBIDDEN -> ConnectionState.Refused
    else -> null
}
