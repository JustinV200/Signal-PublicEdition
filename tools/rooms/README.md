# Rooms

This install's identity, its private links to other Signal installs, and the rooms built
on them: membership, signed logs, join codes, relays, chat and shared files. Two installs
find each other by node id, swap signed hellos over an iroh connection and verify who they
met.

Two processes make it work:

- **The rooms daemon** (Python, `signal_rooms`) holds the identity key, builds and checks
  hellos, and serves a token-gated loopback API to the `rooms` CLI.
- **The iroh sidecar** (Rust, [`sidecar/`](sidecar/README.md)) does the networking only. It
  starts keyless; the daemon gives it the endpoint key and a signed hello over loopback.

## Packages

Each package keeps its own README (what it does, public API, what it depends on).

| Package | Does |
|---|---|
| [`cli`](src/signal_rooms/cli/README.md) | The `rooms` command; commands are discovered from `cli/commands/`. |
| [`daemon`](src/signal_rooms/daemon/README.md) | The daemon, its loopback API, client and context. |
| [`daemon/api/routes`](src/signal_rooms/daemon/api/routes/README.md) | One module per feature adds its routes. |
| [`daemon/workers`](src/signal_rooms/daemon/workers/README.md) | One module per feature adds a background worker. |
| [`store`](src/signal_rooms/store/README.md) | Rooms index, per-room settings, room folder names. |
| [`choices`](src/signal_rooms/choices/README.md) | A room's permissions, on only while the agreement they were given under holds; routes `/choices/notice` and `/choices/notice/seen`. |
| [`identity`](src/signal_rooms/identity/README.md) | Keys, fingerprint, profile. |
| [`hello`](src/signal_rooms/hello/README.md) | Signed hello blobs. |
| [`relays`](src/signal_rooms/relays/README.md) | Relay list. |
| [`member_relay`](src/signal_rooms/member_relay/README.md) | A member's PC relaying for its room; routes `/member_relay/show`, `/set` and `/address`. |
| [`secrets`](src/signal_rooms/secrets/README.md) | Sealing keys at rest. |
| [`sidecar`](src/signal_rooms/sidecar/README.md) | Python side of the iroh sidecar. |
| [`signing`](src/signal_rooms/signing/README.md) | Signed records. |
| [`wire`](src/signal_rooms/wire/README.md) | Frame codec. |
| [`log`](src/signal_rooms/log/README.md) | Log entries and store. |

## CLI

Run from the repo root: `uv run --project tools/rooms --frozen rooms <command>`. Every command
prints JSON, or one plain error line on stderr and exits 1.

| Command | Does |
|---|---|
| `rooms identity init [--name N] [--machine M]` | Makes the identity once (refuses if one exists). Asks for the name if missing; the machine name defaults to this computer's. |
| `rooms identity send\|receive\|activate\|drop` | Moves the identity to another PC. Run by `fleet migrate`, never by hand: `send` refuses unless this PC is moving, `activate` of an arriving identity until the old PC has let go. While one is arriving or has moved away, `identity init` refuses too. |
| `rooms profile show` | Profile, fingerprint and node id (no daemon needed). |
| `rooms profile set [--name] [--machine] [--avatar PATH \| --no-avatar]` | Saves, then reloads a running daemon (`"reloaded": true/false`). |
| `rooms relays show` / `rooms relays set --mode M [--url U ...]` | The relay list; saves and reloads. |
| `rooms daemon [--relay-only]` | Runs the daemon. `--relay-only` is diagnostic: no direct paths. |
| `rooms status` | The daemon's status. |
| `rooms hello NODE_ID [--relay-url U] [--addr IP:PORT ...]` | Meets a peer; prints the verified profile, path, rtt and kx. |
| `rooms peers` | Peers that greeted this install, each verified or with why not. |
| `rooms check` | Setup's verify: identity present, sidecar binary found, daemon running. |
| `rooms post-anyway ROOM_ID` | After a restore, lets a held room post before it has caught up with every member (terminal only, after at least one). |
| `rooms mcp` | The rooms tools for your own agents, on stdio (room agents can't use `rooms`). |

Room agent: ask it from the console or `rooms agent ask --room ID "..."` (also `compact`,
`clear --yes`, `status`, `access`). Your own PC runs your asks unless the room's payer setting says
otherwise; see [src/signal_rooms/agent/README.md](src/signal_rooms/agent/README.md).

The sidecar binary goes in `tools/rooms/bin/` (or set `SIGNAL_ROOMS_SIDECAR`). Get it from the
latest `rooms-sidecar-v*` GitHub release (check it against `SHA256SUMS`) or build it, see
[sidecar/README.md](sidecar/README.md). `register.ps1` / `unregister.ps1` add and remove the
Windows logon task; on Linux, setup installs a systemd user unit.

## Tests

Full suite, from the repo root: `uv run --project tools/rooms --frozen pytest -n 8 --dist loadgroup tools/rooms`.
For a few files leave `-n` off; worker start-up makes small runs slower.

## State files

All under `SIGNAL_ROOMS_STATE_DIR` (a path only) or `tools/rooms/.state`. The folder is
gitignored and already hidden from agents. Room folders (what members see) live in
`SIGNAL_ROOMS_HOME` or `~/Signal Rooms`, one per room, named from the room name.

| File | Holds |
|---|---|
| `identity.json` | Identity and endpoint keys; each seed sealed (DPAPI / keyring AES-GCM), never plain. |
| `profile.json` | Display name, machine name, optional local avatar path. |
| `relays.json` | Relay mode and urls (default: n0's public relays). |
| `daemon.json` | The daemon's loopback port, CLI `token`, `console_token` and pid. Owner-only. |
| `rooms.json` | The rooms index: id, name, folder, status, added time; a direct message also has the other person's key and its files folder. |
| `rooms/<id>/settings.json` | One room's settings (member relay, tool picks, full auto, skill approvals, sync email, file sharing), and what they were agreed to. |
| `member_relay.json` | The member relay's public address, port base and room ports. |
| `member_relay_cert.json` | The member relay's cert, its key sealed. Members pin it. |
| `member_relay_offers.json` | Other members' relay addresses. Owner-only. |
| `test-signing` | Marker file; with `SIGNAL_ROOMS_TEST_SIGNING=1` it lets the CLI token call console-only routes (never in `tools/rooms/.state`). |
| `daemon.lock` | One daemon per state dir. |
| `sidecar.json` | The sidecar's port, token and pid. Owner-only. |
| `daemon.log`, `sidecar.log` | Logs. Never a key, token or hello. |

## Contract

What the Rust sidecar and the Python daemon both implement.

### Process and state file

- Binary name: `signal-iroh-sidecar` (`.exe` on Windows). Crate `signal-iroh-sidecar`.
- argv: **exactly** `--state-file <PATH>`. Anything else (missing, extra or unknown flag) exits 2
  with a one-line usage on stderr. No secrets in argv or env, ever.
- Before spawning, the daemon deletes any old file at `<state_dir>/sidecar.json`, creates it
  empty and restricts it to the owner (icacls on Windows, 0600 on POSIX).
- The sidecar binds the control API on `127.0.0.1:0`, makes a token (32 random bytes, lowercase
  hex, 64 chars) and **writes the file in place** (write+truncate+create; never rename, so the
  daemon's ACL survives; on unix also mode 0600):
  ```json
  {"port": 53122, "token": "<64 hex>", "pid": 12345}
  ```
- stdin: the sidecar reads stdin until EOF and then exits 0 (after closing the endpoint, at most
  2 s). The daemon passes `stdin=PIPE` and never writes, so if the daemon dies the sidecar exits.
- stdout unused. stderr: one-line logs, **never** the key, token or hello bytes. The daemon
  sends stderr to `<state_dir>/sidecar.log` (append).
- The sidecar starts **keyless**: no iroh endpoint until `/v1/start`.

### HTTP rules (control API)

- HTTP/1.1, one request per connection, every reply has `Connection: close` and
  `Content-Type: application/json`.
- Request line `METHOD SP PATH SP HTTP/1.1`; line <= 8 KiB; <= 50 headers; header names
  case-insensitive.
- `Authorization: Bearer <token>` is required on every route, compared in constant time, checked
  **before** the body is read.
- Body: only on POST, `Content-Length` decimal and <= 65536, a JSON object.
- **Malformed, unauthenticated, an unknown method, an oversized line/header/body, or 10 s without
  a complete request: close the socket and send nothing.**
- After auth: unknown path gives `404 {"error":"unknown route"}`; wrong method on a known path
  gives `404` too. A validation failure gives `400 {"error":"<words>"}`. A state conflict gives
  `409 {"error":...}`. A network failure in a hello gives `502 {"error":...}`. Errors never echo
  the key or the hello.
- Request structs refuse unknown fields.

### Routes

**`POST /v1/start`** (once per process)

```json
{
  "endpoint_secret_key": "<64 lowercase hex: 32-byte Ed25519 seed>",
  "relays": {"mode": "public", "urls": []},
  "relay_only": false,
  "hello": "<standard base64 with padding; decoded 1..=16384 bytes>"
}
```

- `relays.mode` is `public` (urls must be `[]`), `custom` or `public_then_custom` (each: 1..=8
  urls). Each url is <= 256 chars, starts with `https://` and parses as an iroh relay url.
- `relay_only: true` removes every IP transport (diagnostic only).
- Endpoint: the n0 preset (n0 DNS address lookup plus the crypto provider, with the OS's DNS
  lookup as a fallback) with the relay mode from `relays`. ALPN list `[b"signal/rooms/hello/0"]`.
- Reply `200 {"node_id": "<64 hex>"}` once bound (it doesn't wait for a relay connection). A
  second call gives `409 {"error":"already started"}`.

**`GET /v1/status`**

```json
{"started": true, "node_id": "<hex>|null", "home_relay": "https://...|null", "direct_addrs": ["192.168.1.5:51820"], "relay_only": false}
```

`home_relay` is the first relay url of the endpoint's address, else null. `direct_addrs` are its
IP addresses as strings. Before start: `started:false`, nulls and `[]`.

**`POST /v1/hello`** (dial a peer and swap hellos)

```json
{"node_id": "<64 hex>", "relay_url": "https://...", "addrs": ["ip:port"]}
```

- `relay_url` is optional (absent or null), validated like the relay urls. `addrs` is optional,
  <= 16, each a socket address. `node_id` must parse as an iroh public key and must not be our
  own (`400`). Not started gives `409`.
- The dial uses the node id plus the given relay and addrs (with none given, n0 discovery
  resolves the id). The whole exchange has a 30 s timeout; timeout or failure gives `502`.
- Reply:

```json
{"remote_node_id": "<hex from the connection's authenticated peer id>", "hello": "<base64 of peer blob>", "rtt_ms": 3, "path": "direct", "kx": "X25519MLKEM768"}
```

- `path`: after the exchange, unless `relay_only`, wait up to 3000 ms for a selected IP path.
  Then the selected path gives `"direct"` if it is an IP path, else `"relay"`. `rtt_ms` is the
  selected path's rtt. `kx` is the name of the negotiated key-exchange group, or `"unknown"`.

**`GET /v1/peers`**

```json
{"peers": [{"node_id": "<hex>", "hello": "<base64>", "seen_at": 1766300000, "path": "direct|relay", "kx": "X25519MLKEM768"}]}
```

Newest first. `seen_at` is unix seconds.

### The iroh wire protocol (ALPN `signal/rooms/hello/0`)

1. The dialer opens one bi stream, writes its hello, then finishes the stream.
2. The acceptor reads it with a 16384-byte cap (over the cap or empty: close the connection with
   code 1 `bad hello`, record nothing). It writes its own hello, finishes, then records
   `{node_id: remote id, hello, seen_at, path, kx}`.
3. The dialer reads the reply with the same cap (empty or over: `502`), then closes with code 0.

- Acceptor per-connection timeout 10 s. At most 32 concurrent handler tasks; when full, refuse the
  new connection at once (iroh's `Incoming::refuse()`).
- Seen peers are keyed by node id (a re-greeting replaces its entry), capped at 256 (evict the
  oldest `seen_at`).
- The sidecar **does not** check hellos: it's networking only. Python verifies.

### Hello blob (Python builds and checks it; the sidecar treats it as opaque bytes)

Blob = UTF-8 JSON, <= 16384 bytes:

```json
{"payload": "<std base64 of payload bytes>", "sig": "<std base64 of 64-byte Ed25519 signature>"}
```

Payload bytes are `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`
encoded as UTF-8, of:

```json
{
  "domain": "signal/rooms/hello",
  "v": 1,
  "identity": {"alg": "ed25519", "v": 1, "public_key": "<64 hex>"},
  "endpoint_id": "<64 hex, the iroh node id>",
  "profile": {"v": 1, "display_name": "Sam", "machine_name": "DESKTOP-1", "fingerprint": "ABCD-..."}
}
```

Signature = identity key Ed25519 over `b"signal-rooms hello v1\x00" + payload_bytes`. The verifier
checks the **transmitted payload bytes**, so nothing is re-canonicalised on that side.

**Verify order** (`verify_hello(blob, remote_node_id)`, raising `HelloError` with a reason in words):

1. `len(blob) <= 16384`, else "too large".
2. Outer: a JSON object with exactly the keys `payload` and `sig`, both text. Base64 decodes
   strictly; the signature is 64 bytes.
3. Payload: a JSON object with exactly the keys `domain, v, identity, endpoint_id, profile`.
   `domain == "signal/rooms/hello"`, `v == 1` (an int, not a bool), else "unsupported hello version".
4. `identity` has exactly the keys `alg, v, public_key`; `alg == "ed25519"` and `v == 1`, else
   "unsupported identity key alg/version". `public_key` is 64 lowercase hex.
5. Ed25519 verify over context + payload bytes, else "bad signature".
6. `endpoint_id` must equal the TLS-authenticated node id the sidecar reports (lowercased), else
   "hello is for another node" (this stops replays).
7. `profile` validates (names below) and `profile.fingerprint` matches the key, else
   "fingerprint doesn't match key".

### Identity, keys, profile, relays

- **Fingerprint ("Signal fingerprint v1"):** `d = sha256(b"signal-fingerprint\x00ed25519\x00v1\x00"
  + public_key_32)`; take `d[:20]`, base32 (32 chars, no padding), split into 8 groups of 4
  joined by `-`. Shape `K7Q4-MZ2A-...` (39 chars).
- **`identity.json`:** `{"v": 1, "identity": {...}, "endpoint": {...}}`, each key record
  `{"alg": "ed25519", "v": 1, "public_key": "<64 hex>", "secret_blob": "<b64 of protect(seed,
  entropy)>", "created": "<iso time>"}`. The endpoint key's public half is the node id. The two
  entropies differ (`signal-rooms identity-key v1`, `signal-rooms endpoint-key v1`), so swapping
  the blobs fails. The keys are generated separately. A seed is never written unencrypted and
  never goes in argv or env.
- **`profile.json`:** `{"v":1, "display_name":"...", "machine_name":"...", "avatar_path": null|"<abs path>"}`.
  Names are stripped text of 1..=64 characters with no Unicode `Cc` or `Cf` character (this blocks
  control and bidi tricks). `avatar_path` must name an existing file when set.
- **`relays.json`:** `{"v":1, "mode":"public", "urls":[]}` (the default when missing). Same rules
  as `/v1/start`; each url must have a host and no user name or password.

### Rooms daemon API (CLI to daemon)

POST only, bearer token, JSON object body, strict parser (a copy of analysis-chamber's).

- **Two tokens.** `daemon.json` holds `token` (the CLI's) and `console_token` (the Signal
  console's). A route says who may call it; a console-only route (every signing route) answers
  the CLI token with `403 {"error":"this needs the Signal console"}`. Test-signing exception:
  `SIGNAL_ROOMS_TEST_SIGNING=1` plus a `test-signing` file in the state dir lets the CLI token
  through, and is refused for `tools/rooms/.state`.
- **Discovered, not listed.** Route modules (`daemon/api/routes/`), workers (`daemon/workers/`)
  and CLI commands (`cli/commands/`) are found by name; a feature adds files and edits no shared
  one. A bad route module stops the daemon (exit 4).

| Route | Body | Reply 200 |
|---|---|---|
| `/status` | `{}` | `{"node_id","fingerprint","display_name","machine_name","relays":{mode,urls},"relay_only":bool,"sidecar":{"running":bool,"restarts":int,"home_relay":str\|null,"direct_addrs":[...]}}` |
| `/hello` | `{"node_id": str, "relay_url"?: str\|null, "addrs"?: [str]}` | `{"peer": {"node_id","fingerprint","display_name","machine_name","identity_key":{"alg","v","public_key"}}, "path","rtt_ms","kx"}` |
| `/peers` | `{}` | `{"peers":[{"node_id","seen_at","path","kx","verified":true,"peer":{...}} or {"node_id","seen_at","path","kx","verified":false,"error":"<reason>"}]}` |
| `/reload` | `{}` | `{"ok": true}` (re-reads profile and relays, re-signs, restarts the sidecar) |

A refused hello (verification failed, sidecar error, not running) gives `400 {"error":"..."}`. The
identity key lives only in the daemon process at runtime.

## Two-install proof

`uv run --project tools/rooms --frozen python tools/rooms/scripts/two_installs.py [--mode direct|relay|both] [--keep]`
makes two installs in temp folders (separate keys), starts both daemons and has A greet B by
node id over real iroh links: it checks the verified profiles both ways, the path (direct, or
relay with `--relay-only`) and `kx == X25519MLKEM768`. It needs the sidecar binary.
`tests/integration/test_two_daemons.py` runs two daemons offline and skips without the binary.

To test on two machines:

1. From one machine to a Linux one: copy the Linux CI artifact to its `tools/rooms/bin/`,
   sync, run `rooms identity init --name second` and `rooms daemon &`; from the first
   machine run `rooms hello <its node id>`, then `rooms peers` on the second shows the
   first `verified: true`. Record path and kx; repeat with `--relay-only` on both.
2. Run `two_installs.py --mode both` on each Linux distribution you use.
3. Across two networks with NAT between them (a phone hotspot, for example).

## Security notes

- Both loopback APIs bind 127.0.0.1 only, check the token in constant time before the body and
  close bad requests without a reply.
- The endpoint seed exists only in daemon memory and in the `/v1/start` loopback body: never on
  disk unencrypted, in argv, env or logs. The identity key never leaves Python, and only the
  daemon decrypts it (`identity init` makes it once). The one exception is a move to another PC:
  `identity send` pipes the keys to `identity receive` there, which seals them again.
- A peer's hello is trusted only after the signature, alg/version, authenticated node id and
  fingerprint checks all pass.
- While this install has no room and nobody is paired, any node that knows our node id can
  fetch our signed profile (display name, machine name, fingerprint) with a hello. Once
  there's a room or a pairing, `hello_open` goes off and only admitted nodes can
  (`sync/peers.py`).
- TODO: the avatar isn't sent over the link; the hello carries only names and the
  fingerprint.
