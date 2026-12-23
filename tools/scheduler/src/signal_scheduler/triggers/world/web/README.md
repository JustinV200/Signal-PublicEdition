# triggers/world/web

The guarded fetcher behind the web page trigger.

- `address.py`: `check_url` allows only `https://host[:443]/...` with no user info, no localhost name and no refused address literal. `is_public_address` refuses loopback, private, link-local, multicast, shared, reserved and unspecified addresses, including IPv4 hidden in IPv6 (mapped, 6to4, Teredo, NAT64).
- `fetch.py`: `fetch_page` checks every hop. It resolves the name and refuses it if any of its addresses isn't public, then pins the request to a checked address. It refuses the reply unless the socket's real peer is that address (DNS rebinding). Redirects go through the same checks, at most 5. The whole fetch has a 20 s deadline and a 2 MB cap.
- `https.py`: the real lookup and the pinned TLS request (SNI and the certificate check use the name, no proxy, chunked reads under the deadline).
- `page_text.py`: the page's readable text (scripts and styles dropped), which the trigger hashes.

- **API:** `check_url`, `WebTarget`, `WebRefused`, `is_public_address`, `fetch_page`, `WebNet`, `Target`, `Response`, `live_web_net`, `page_text`.
- **Depends on:** `triggers.world.common` (`WorldError`).
