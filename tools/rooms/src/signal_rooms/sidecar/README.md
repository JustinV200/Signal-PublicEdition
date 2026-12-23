# sidecar (Python side)

Talks to and supervises the Rust iroh sidecar (built from `tools/rooms/sidecar/`).

- `client.py`: `HttpSidecarLink` calls the sidecar's loopback API and type-checks every reply;
  `SidecarLink` is the small interface the service uses (tests fake it); `read_sidecar_state`
  reads `sidecar.json` once it is whole and belongs to the child's pid.
  `MsgLink` is its message half: `send` (one frame out, its reply back), `inbox_next` and
  `inbox_reply` (requests from admitted peers), `admit` and `links`. Frames are `bytes` (1 to
  1 MiB; base64 stays inside the client). A send is delivered at most twice, so frames must be
  idempotent. The sidecar README has the wire contract.
- `client_checks.py` (reply checks, frame coding, `SidecarError`, shared limits) and
  `pair_client.py` (`PairCalls`, the rendezvous half of `HttpSidecarLink`; `PairLink` is its
  interface). A rendezvous is a short-lived second endpoint on a key the caller gives, for
  join-code pairing: `rendezvous_open(key, ttl_s)`, `rendezvous_dial(node_id, frame)` (1 to
  32 KiB, from the main endpoint) and `rendezvous_close`. Strangers who know the code reach it
  with no admission, so `inbox_next` items now carry `via` ("msg" or "pair") and `rendezvous`;
  **consumers must dispatch on `via` first**, and ignore pair items unless they are the pairing
  code. The key is sent as hex and never logged.
- `relay_client.py` (`RelayCalls`, the member relay half; `RelayLink` is its interface):
  `relay_start`, `relay_stop`, `relay_list`, `relay_used_bytes` and `relay_routes`. The relay's key travels only in
  the `start` body.
- `process.py`: `SidecarSupervisor` spawns the binary with `--state-file`, waits for the state
  file, sends `/v1/start`, restarts the child with 1..30 s backoff, and checks the node id it
  reports matches the endpoint key. The child exits by itself when its stdin pipe closes.

No secret goes in argv or env: the endpoint seed travels only in the `/v1/start` loopback body.
Depends on `signal_rooms.owner_only`.
