# signal-iroh-sidecar

Signal rooms' iroh sidecar. It is **networking only** and starts **keyless**: it holds no identity, signs nothing and checks no hello. The rooms daemon (Python, `tools/rooms`) starts it, hands it the endpoint key over a token-gated loopback API, and verifies every hello itself.

The full contract (state file, HTTP rules, routes, wire protocol, hello blob) is in the rooms README: [tools/rooms/README.md](../README.md). This file covers building and the sidecar's own choices.

## Layout

| Path | Job |
|---|---|
| `src/main.rs`, `src/lib.rs` | argv, runtime, state file, stdin watcher |
| `src/control/` | strict loopback HTTP server (`http.rs` reader/writer, `routes.rs` dispatch) |
| `src/api_types.rs`, `src/api_msg.rs` | request and reply structs, validation (hello/start; message routes) |
| `src/app.rs` | shared state: token plus the iroh endpoint once started |
| `src/net/` | endpoint setup, accept loop (routes by ALPN), hello exchange, link facts, seen peers, DNS with the OS fallback (`dns.rs`) |
| `src/api_pair.rs`, `src/app/pair.rs`, `src/control/pair_routes.rs` | rendezvous route shapes and validation, the `App` calls, the `/v1/rendezvous/*` dispatch |
| `src/net/rendezvous/` | pairing endpoints: `mod.rs` (open set, ttl, close), `serve.rs` (accept loop, no admission), `dial.rs` (joiner side) |
| `src/relay/` | member relays: `server.rs` (one room's relay), `admit.rs` (the gate), `pins.rs` (pinned certs), `keeper.rs` (links through them), `mod.rs` (the running set) |
| `src/api_relay.rs`, `src/app/relay.rs`, `src/control/relay_routes.rs` | member relay route shapes and validation, the `App` calls, the `/v1/member_relay/*` dispatch |
| `src/net/msg/` | message transport: `send.rs` (outbound), `serve.rs` (inbound streams), `conns.rs` (link table, idle sweep), `inbox.rs` (queue for Python), `admit.rs` (admission) |
| `tests/` | control API and two-sidecar loopback tests (`hello_link.rs`, `msg_link.rs`, `rendezvous.rs`) (hermetic, `NetMode::LoopbackOnly`) and `member_relay.rs` (`NetMode::RelayLoopback`) |

## Build

- **CI** (`.github/workflows/rooms-sidecar.yml`) builds the release binaries on MSVC and Linux with `cargo build --locked --release`.
- **Local windows-gnu**: `.\tools\rooms\sidecar\scripts\cargo-gnu.ps1 build --release` (cargo args pass through, for example `test`). PowerShell drops a bare `--` given to a script, so only `clippy ... -- -D warnings` is handled for you (the script puts the separator back before the first `-D/-W/-A`; `-F` is not matched because it is cargo's short `--features`); for anything else quote it: `test '--' --nocapture`. GNU ld can't link the cdylib targets that `iroh` and `iroh-relay` declare ("export ordinal too large"), so the script copies both crates to `.vendor/` with the cdylib crate-type removed and patches them in through `--config`. It restores `Cargo.lock` afterwards (and, if an interrupted run left `.vendor/Cargo.lock.orig`, restores from it first with a warning), and `Cargo.toml` stays clean.
- Clippy prints one deprecation warning from the vendored `iroh-relay` (`rustls::crypto::ring::default_provider`). It isn't ours and doesn't fail `-D warnings`.

## Choices worth knowing

- **Post-quantum:** iroh 1.7's default features include `tls-ring-ml-kem` (ring plus the pure-Rust `ml-kem` crate), so links negotiate `X25519MLKEM768`. Every hello reply and seen-peer entry reports the negotiated group as `kx`; the Rust hello test asserts it.
- **DNS:** iroh 1.7 (through simple-dns 0.13) reads an answer's EDNS status from the wrong byte, so it rejects every good answer from a DNS server that rewrites all TTLs, as VMware's does. When an A or AAAA lookup fails in iroh's own resolver, `src/net/dns.rs` asks the operating system instead. That lookup goes through the user's own system DNS settings (the names are relay hosts, `dns.iroh.link` and node ids). A timeout or "no such name" isn't asked again: with DNS not answering, each OS lookup would hold a thread that can't be cancelled. iroh's separate fallback to Cloudflare, Google and Quad9 is unchanged. Delete the file when an iroh update reads these answers, which its test reports by failing.
- **Relay order gap:** iroh keeps relays as a set and picks the home relay by latency. `public_then_custom` is therefore the union of the public map and the custom URLs, not an ordering.
- **`path` in `/v1/peers`:** the acceptor keeps a weak connection handle (it doesn't keep the link open) with each seen peer. While the link is open, `path` is the selected path at the time of the request, so a link that hole punching moved to a direct IP path reads `direct`. Once the dialer hangs up, `path` is the value recorded at greeting time, usually `relay` because punching hadn't finished. It is a label, not a promise about later traffic.
- **Parent death:** the daemon holds the sidecar's stdin and never writes. EOF on stdin means the daemon is gone; the sidecar closes the endpoint (at most 2 s) and exits 0.
- **No secrets in logs:** stderr gets one-line notes only, never the key, token or hello bytes. The key and token are never in argv or env.
- **Busy acceptor:** past 32 concurrent hello handlers a new connection is refused at once (`Incoming::refuse`) rather than closed with a custom code. This avoids spawning a task for it.
- `NetMode::LoopbackOnly` (Minimal preset, no relays, bound to 127.0.0.1) exists for tests only; `main` always uses `NetMode::N0`.

## Message transport (M4)

These rules extend the rooms README's contract. Opaque frames travel over ALPN `signal/rooms/msg/0`: one bi stream per request, the reply on the same stream. The sidecar never parses a frame; Python validates. Frames are standard base64 of 1..=1048576 bytes. The body cap is per route: `/v1/send` and `/v1/inbox/reply` accept 1.5 MiB, the rest 64 KiB. Over-cap bodies are still dropped with no reply.

| Route | Body | Reply |
|---|---|---|
| `POST /v1/send` | `{node_id, relay_url?, addrs?, frame, timeout_ms?}` (timeout 1..=30000, default 15000) | `{frame, path, kx}` or 502 |
| `POST /v1/inbox/next` | `{wait_ms}` (0..=25000) | `{id, node_id, frame, path}` (pair items add `via: "pair"` and `rendezvous`), or `{}` when nothing came |
| `POST /v1/inbox/reply` | `{id, frame}` | `{}`; 409 `unknown or expired inbox id` |
| `POST /v1/admit` | `{node_ids, hello_open}` (at most 512) | `{admitted: n}`; replaces the whole set |
| `GET /v1/links` | none | `{links: [{node_id, path, rtt_ms, dir: "in"/"out", idle_s}]}`, `[]` before start |

Before start: `/v1/send` is 409 `not started`; `/v1/admit` and `/v1/inbox/next` work (the inbox just stays empty). Sending to our own id is 400.

**Wire steps.** The sender writes the frame and finishes its half; the receiver reads up to 1 MiB, queues the request, waits up to 30 s for Python's `/v1/inbox/reply`, then writes the reply and finishes. Both inbound and outbound links serve requests, so either side may ask on any link.

**Codes** (stream resets and connection closes) and the words a failed `/v1/send` shows:

| Code | Meaning | 502 words |
|---|---|---|
| 10 | link closed while idle | `link closed while idle` |
| 11 | frame over 1 MiB (the link is closed) or empty (stream reset) | `peer refused: frame too large` |
| 12 | inbox full (256 in all, 8 per peer) or link table full (128) | `peer is busy: inbox full` |
| 13 | Python gave no reply in 30 s | `peer gave no reply in time` |
| 14 | sender not admitted | `peer refused: not admitted` |
| other | | `peer closed the link` |

Other 502s: `send timed out` (the whole call is bounded by `timeout_ms`), `couldn't connect to peer: ...`, `peer reply too large`, `peer sent an empty reply`. A hello closed to the dialer is closed with code 4 and not recorded. A connection on an unknown ALPN is closed with code 5. A peer may have at most 8 request streams open per link (set in the endpoint's transport config); a ninth can't open until one finishes.

**Admission.** A link from a node that isn't admitted is closed with code 14 and nothing is queued. The check also runs on every stream, so a link *we* dialed can't be used by an unadmitted peer to send requests. `hello_open` (default true) lets any node fetch our hello; with `false` only admitted nodes can. The daemon turns `hello_open` off once this install has a room or a pairing (`signal_rooms/sync/peers.py`).

**Reuse.** One link per node is reused for every send and closed after 60 s without a request (the sweeper runs every 10 s; QUIC keep-alives mean a link never idles out by itself). If a *reused* link turns out dead the sender redials once and sends again, so **delivery is at most twice and frames must be idempotent**. The sidecar never logs frame bytes.

## Rendezvous (M4 pairing)

Join-code pairing needs a stranger to reach an inviter before any admission exists. The caller (U12b) derives a key from the code's public part and asks for a **rendezvous**: a short-lived second iroh endpoint bound with that key, listening only on ALPN `signal/rooms/pair/0`. The sidecar never parses a frame; SPAKE2 and the payload are Python's.

| Route | Body | Reply |
|---|---|---|
| `POST /v1/rendezvous/open` | `{secret_key, ttl_s}` (64 lowercase hex; ttl 1..=86400) | `{node_id, direct_addrs}`; 409 `rendezvous already open`, 409 `at most 16 rendezvous open`, 409 `not started`, 400 `secret_key is the endpoint's own` |
| `POST /v1/rendezvous/dial` | as `/v1/send` (frame at most 32768 bytes) | `{frame, path, kx}`; 502 `couldn't reach the rendezvous: ...` |
| `POST /v1/rendezvous/close` | `{node_id}` | `{closed: bool}` |

- **No admission, by design.** Anyone who can find the rendezvous node id (a function of the code) may send requests. Each request frame (at most 32 KiB; over that the link is closed with code 11) goes to the **same inbox** as messages, tagged `via: "pair"` and `rendezvous: <node id>`, with the sender's TLS-authenticated node id. Python answers with `/v1/inbox/reply`. Consumers must dispatch on `via` first: pair items come from strangers.
- **Caps.** 16 rendezvous open, 8 links each (a link lives at most 60 s), 8 request streams per link, 32 pair items in flight in total (over that the stream is reset with code 12, so strangers can't fill the inbox members use). Codes 11, 12 and 13 are the message transport's.
- **Ending.** A rendezvous closes at its ttl or on `/v1/rendezvous/close`; the same key can then be opened again. Shutdown closes all of them.
- **Why dial from the main endpoint.** The joiner dials the rendezvous node id with `/v1/rendezvous/dial` from its main endpoint (the ALPN is chosen per dial), so the inviter sees the joiner's real node id and can admit it for the redial. A fresh link per call; nothing is stored.
- **Keys.** The rendezvous key arrives over the loopback API only, is never logged and is not echoed in errors. Discovery uses the same n0 publisher as the main endpoint, so a dialer finds a rendezvous by node id alone.

## Member relay (M4)

A member with a reachable port runs an iroh relay for one room, on one TCP port. Python (`signal_rooms.member_relay`) makes the cert, decides the members and passes offers around; the sidecar runs the relay and uses other members' ones.

| Route | Body | Reply |
|---|---|---|
| `POST /v1/member_relay/start` | `{room_id, bind, public_ip, public_port?, cert_der, key_der, members}` | `{relay_url, local_url}`; replaces a running relay of that room |
| `POST /v1/member_relay/stop` | `{room_id}` | `{stopped: bool}` |
| `GET /v1/member_relay/list` | none | `{relays: [{room_id, relay_url, members: n, clients: [node ids]}], used_bytes}`; `used_bytes` is what all relays carried (in plus out) since this sidecar started |
| `POST /v1/member_relay/routes` | `{routes: [{relay_url, cert_der, peers}]}` | `{routes: n}`; replaces the whole set and its pins |

- **Input.** `room_id` is 64 lowercase hex; certs and keys are base64 of 1..=1536 bytes (key PKCS8); `bind` is `0.0.0.0`, `[::]` or loopback (port 0 only on loopback); at most 256 unique members; at most 8 routes of 64 peers (a bad route is left out, the others apply; an id of 64 hex characters that isn't a key is skipped here and in `/v1/admit`); a route url is exactly `https://<ip>:<port>`. At most 4 relayed rooms (409); `start` and `routes` are 409 before `/v1/start`; a port that can't be opened is 502.
- **https only, our own accept loop.** `RelayService` is served directly, so there is no plain-http listener and no static page.
- **Admission fails closed.** Only the ids given at start get in; closing empties the set and keeps disconnecting for 40 s, because a client that passed the check just before registers just after.
- **Pins.** A member's cert is trusted by its exact bytes, only for its IP address, never for a DNS name and never by a rendezvous endpoint. Everything else uses the webpki roots, as before.
- **Never in the relay map.** A member relay is only a dial hint: the keeper dials each listed peer that has no live link (peers it has never dialed at once, then 4 per route every 40 s, at most 8 at a time per route, so a dead relay delays no other) and adopts the link, so `/v1/send` reuses it. A changed route url doesn't make a peer new. A peer already reachable some other way keeps that link.
- **Limits.** A room's relay reads 2 MB/s, split evenly between its members and never under 200 KB/s each (`server.rs`), and takes 10 new connections a minute from each member (`admit.rs`). The monthly data limit is Python's ([member_relay](../src/signal_rooms/member_relay/README.md)).
- **No addresses.** There is no tracing subscriber, so iroh-relay's spans (which hold peer addresses) go nowhere. Never add one.
- **IPv4 only in practice.** iroh-relay 1.7.0's client passes a bracketed IPv6 host to TLS as the server name, so an IPv6 relay never connects.

## Dependencies (all `=`-pinned, `Cargo.lock` committed)

| Crate | Why |
|---|---|
| `iroh` | the QUIC/p2p endpoint, relays, discovery |
| `iroh-relay` (`server`) | the relay a member runs for its rooms; the version iroh uses |
| `rustls` | TLS types for the relay's cert and the pinned-cert check |
| `rcgen`, `http` (tests only) | relay test certs; a client request for the gate's test |
| `noq` | iroh's QUIC layer; read the negotiated key-exchange group |
| `tokio` | async runtime, loopback TCP, timers, stdin |
| `serde`, `serde_json` | control API bodies |
| `data-encoding` | hex and base64 (already in iroh's tree) |
| `subtle` | constant-time token compare |
| `getrandom` | token bytes from the OS |
