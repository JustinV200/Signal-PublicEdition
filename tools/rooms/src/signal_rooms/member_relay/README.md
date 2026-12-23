# member_relay

A member with a reachable port turns on "relay for this room" (off by default). Their sidecar
then runs one iroh relay for that room only, and the other members use it next to their normal
relay list.

## Public API

`RelayHost` (keeps the sidecar matching the logs and settings; `describe`, `own_offers`),
`Announcer` (tells members our address), `OfferBook` (what they told us), `Offer`/`parse_offer`,
`RelayHostConfig`/`load_config`/`update_config`/`check_public_ip`, `relay_members`, `load_or_create_cert`,
`MemberRelayError`. `usage.py` counts this PC's relayed data by month. `routes.py` shares the sidecar's route places between rooms. The daemon side is
`daemon/workers/sync_relay.py` and
`daemon/api/routes/member_relay.py` (`/member_relay/show`, and console only `/set`, `/address`).

## Files in the state folder

- `member_relay.json`: the public address (null: one the sidecar sees), port base and room ports.
- `member_relay_cert.json`: the relay cert, its key sealed by the secret store. Members pin the
  cert, so it is never replaced on its own.
- `member_relay_usage.json`: bytes relayed this calendar month (UTC).
- `member_relay_offers.json`: the other members' offers (owner-only: it holds their addresses).

## Security rules

- The switch belongs to one membership (`choices/`): after a leave, a kick or a room end it
  stays off until the person turns it on again.
- Only current members of that room are admitted and told the address. A change of members
  restarts the relay; if the restart fails, the relay is stopped.
- The address travels over the authenticated link, never in the signed log. An offer is filed
  under the sender's key.
- Limits are fixed, below.
- A member's cert is trusted only for its own IP address, never for a DNS name.
- The member who relays learns more than the others: which members connect (and their IP
  addresses), who talks to whom, when and how much. The content stays encrypted. Signal's relay
  never logs, stores or shows any of it.
- Loopback offers and binds work only with test signing on and `SIGNAL_ROOMS_RELAY_LOOPBACK=1`.
- IPv4 only for now: iroh-relay 1.7.0 can't check TLS for an IPv6 address in a url.

## Limits

| Limit | Value |
|---|---|
| Speed, per room relay | 2 MB/s in, split evenly by the number of members, never under 200 KB/s each |
| New connections | 10 a minute per member node |
| Data, all rooms of this PC | 20 GB a calendar month (UTC), in plus out |

Past the data limit the relays and their offers stop until next month; chat goes on over other
paths.

Accepted limits:
- Up to 10 s of counting is lost when a process dies; traffic in those 10 s can pass the cap.
  Pings and refused connections aren't counted. A clock set back a month starts a new count.
- An idle member's speed share isn't lent out, several rooms add up, and one noisy member can use
  the whole month (turn the relay off or kick them). There is no usage display or warning.
- Every membership change restarts that room's relay for a moment. Strangers can still open TCP
  connections to the port. A hung (not dead) rooms daemon leaves the relay on its last member set,
  and a kick applies only once this PC has synced it.

## To test on two machines

A non-loopback bind opens the Windows Firewall dialog, and allowing it needs admin.

1. In the console set the PC's public address and port base, then turn the relay on for a room.
   Allow `signal-iroh-sidecar.exe` in the firewall dialog (private and public).
2. Forward TCP 7843 (up to 7846 for four rooms) on the router to this PC.
3. A member on another network (a VM behind NAT, or a phone hotspot) starts with `--relay-only`
   and a dead custom relay (`https://127.0.0.1:9`). `reached` turns true on the relaying PC and a
   chat line arrives. A dead relay list alone isn't enough: iroh still dials public relays it
   learns from discovery, so block them on that network or the member relay may never be used.
4. Repeat with the Linux sidecar as the relaying install.

Depends on `signal_rooms.sync`, `sidecar`, `store`, `choices`, `secrets`, `wire`, `checks`, `owner_only`.
