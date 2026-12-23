// The error the protocol package throws for a /ws message that breaks audiohub's wire format.
// Mirrors FrameError in tools/audiohub/src/audiohub/phone/protocol.py.
package io.github.justinv200.glasses.protocol

/** A WebSocket message from the hub doesn't match the phone bridge protocol. */
class FrameException(message: String, cause: Throwable? = null) : Exception(message, cause)
