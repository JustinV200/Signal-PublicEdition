// Tests the /ws text messages against audiohub's protocol.py: the three hub messages
// (mic_message, stop_message, status_message) and the one ack parse_played accepts.
package io.github.justinv200.glasses.protocol

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

class ControlMessagesTest {
    @Test
    fun parsesTheHubMessages() {
        val cases = mapOf(
            """{"type": "mic", "on": false}""" to HubControl.Mic(isOn = false),
            """{"type": "stop"}""" to HubControl.Stop,
            """{"type": "status", "label": "thinking", "detail": "\"what time is it\""}""" to
                HubControl.Status("thinking", "\"what time is it\""),
        )
        for ((text, expected) in cases) {
            assertEquals(expected, parseHubControl(text))
        }
    }

    @Test
    fun ignoresUnknownTypesButRejectsBrokenMessages() {
        assertNull(parseHubControl("""{"type": "something-newer"}"""))
        for (text in listOf("not json", """{"type": "mic"}""", """{"type": "status", "label": "x"}""")) {
            assertThrows(FrameException::class.java) { parseHubControl(text) }
        }
    }

    @Test
    fun playedAckHasExactlyTypeAndId() {
        // parse_played requires exactly the keys {type, id} and id a non-negative int.
        val message = JSONObject(playedMessage(4_000_000_000L))
        assertEquals(2, message.length())
        assertEquals("played", message.getString("type"))
        assertEquals(4_000_000_000L, message.getLong("id"))
    }
}
