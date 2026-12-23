// The /ws text (JSON) messages in both directions.
// Hub -> phone: mic_message, stop_message and status_message in
// tools/audiohub/src/audiohub/phone/protocol.py; page/app.js receive() handles them and
// ignores any other type. Phone -> hub: only {"type":"played","id":N}, which parse_played
// checks strictly (exactly those two keys, a non-negative int id, at most 256 characters).
package io.github.justinv200.glasses.protocol

import org.json.JSONException
import org.json.JSONObject

/** A control message from the hub. */
sealed interface HubControl {
    /** Send mic audio (true) or drop it (false). Only half-duplex hubs send false. */
    data class Mic(val isOn: Boolean) : HubControl

    /** Cut all speech playing or queued, without acking it. */
    data object Stop : HubControl

    /** The hub's status line, for example ("thinking", "\"what time is it\""). */
    data class Status(val label: String, val detail: String) : HubControl
}

/**
 * Parse one text message from the hub.
 *
 * @param text The message as received.
 * @return The control message, or null for a type this app doesn't know (the browser page
 *     ignores those too, so a newer hub keeps working).
 * @throws FrameException If it isn't a JSON object, or a known type lacks its fields.
 */
fun parseHubControl(text: String): HubControl? {
    try {
        val message = JSONObject(text)
        return when (message.optString("type")) {
            "mic" -> HubControl.Mic(message.getBoolean("on"))
            "stop" -> HubControl.Stop
            "status" -> HubControl.Status(message.getString("label"), message.getString("detail"))
            else -> null
        }
    } catch (error: JSONException) {
        throw FrameException("bad control message from the hub: ${error.message}", error)
    }
}

/**
 * The ack for a speech chunk that has (nearly) finished playing.
 *
 * @param id The chunk's id from its header.
 * @return `{"type":"played","id":<id>}`, the only text the hub accepts from the phone.
 */
fun playedMessage(id: Long): String = """{"type":"played","id":$id}"""
