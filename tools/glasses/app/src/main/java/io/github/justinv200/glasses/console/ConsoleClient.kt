// The app's two native calls to the console's phone door, over OkHttp: trade a pairing key
// for a device token, and a device token for a one-time page login key. Both send the
// door's own Origin (guard.py demands it on every POST); `tailscale serve` adds the
// Tailscale-User-Login header itself. Redirects are off, so the token never leaves the door.
package io.github.justinv200.glasses.console

import android.util.Log
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.io.IOException

/** server/remote/guard.py PAIR_PATH. */
const val PAIR_PATH = "/api/remote/pair"

/** server/remote/guard.py REMOTE_LOGIN_KEY_PATH. */
const val LOGIN_KEY_PATH = "/api/remote/login-key"

/** server/remote/guard.py DEVICE_TOKEN_HEADER. */
const val DEVICE_TOKEN_HEADER = "X-Console-Device"

private val JSON_TYPE = "application/json".toMediaType()
private const val TAG = "ConsoleClient"

/** Blocking calls to the phone door: run them off the main thread. They never throw for network errors. */
class ConsoleClient(
    private val http: OkHttpClient = OkHttpClient.Builder()
        .followRedirects(false)
        .followSslRedirects(false)
        .build(),
) {
    /** Pair with [link]'s door: Paired, or the reason it didn't. */
    fun pair(link: ConsoleLink): ConsoleReply {
        val body = JSONObject().put("key", link.pairKey).toString()
        return post(link.address, PAIR_PATH, body, emptyMap(), ::pairReplyFor)
    }

    /** A login key for the page: LoginKey, or the reason there is none. */
    fun loginKey(paired: PairedConsole): ConsoleReply {
        val headers = mapOf(DEVICE_TOKEN_HEADER to paired.deviceToken)
        return post(paired.address, LOGIN_KEY_PATH, "{}", headers, ::loginKeyReplyFor)
    }

    private fun post(
        address: ConsoleAddress,
        path: String,
        body: String,
        headers: Map<String, String>,
        read: (Int, String, String?) -> ConsoleReply,
    ): ConsoleReply {
        val request = Request.Builder()
            .url(address.apiUrl(path))
            .header("Origin", address.origin)
            .apply { headers.forEach { (name, value) -> header(name, value) } }
            .post(body.toRequestBody(JSON_TYPE))
            .build()
        return try {
            http.newCall(request).execute().use { response ->
                read(response.code, response.body?.string().orEmpty(), response.header(PROBLEM_HEADER))
            }
        } catch (error: IOException) {
            // No answer (TLS failures are IOExceptions too): the screen says so and retries.
            Log.w(TAG, "no answer from the phone door at ${address.host}", error)
            ConsoleReply.Unreachable
        }
    }
}
