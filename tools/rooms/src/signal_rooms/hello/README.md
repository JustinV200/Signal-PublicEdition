# hello

The signed hello two installs swap when they first meet.

- `build_hello(identity, profile)` signs the payload with the identity key.
- `verify_hello(blob, remote_node_id)` is the only gate a peer's bytes pass through. It returns a
  `PeerProfile` or raises `HelloError` saying which check failed. The order of checks is in the
  contract (`tools/rooms/README.md`, "Hello blob").

The sidecar never looks inside a hello. Depends on `signal_rooms.identity`.
