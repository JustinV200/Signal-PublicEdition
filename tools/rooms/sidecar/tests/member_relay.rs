//! Member relays on loopback: relay-only endpoints whose only way to each other
//! is a room relay run by one of them. Admission, pins, restart and validation.

mod common;

use std::time::Duration;

use common::{Server, spawn_echo, spawn_server_in};
use data_encoding::{BASE64, HEXLOWER};
use iroh::SecretKey;
use serde_json::{Value, json};
use signal_iroh_sidecar::app::NetMode;

/// Longer than the keeper's dial timeout would need on loopback.
const NO_LINK_FOR: Duration = Duration::from_secs(4);

struct Cert {
    cert: String,
    key: String,
}

fn cert() -> Cert {
    let made = rcgen::generate_simple_self_signed(vec!["signal-member-relay".to_string()]).unwrap();
    Cert {
        cert: BASE64.encode(made.cert.der()),
        key: BASE64.encode(&made.signing_key.serialize_der()),
    }
}

fn id(seed: u8) -> String {
    SecretKey::from_bytes(&[seed; 32]).public().to_string()
}

fn room(byte: u8) -> String {
    HEXLOWER.encode(&[byte; 32])
}

/// A started server with `[seed; 32]` that admits seeds 1..=20 and echoes.
async fn node(seed: u8) -> Server {
    let server = spawn_server_in(NetMode::RelayLoopback).await;
    assert_eq!(server.start(seed, b"hello").await.0, 200);
    let everyone: Vec<String> = (1..=20).map(id).collect();
    assert_eq!(server.admit(&everyone, true).await.0, 200);
    spawn_echo(&server);
    server
}

fn start_body(room_id: &str, cert: &Cert, members: &[u8]) -> Value {
    json!({
        "room_id": room_id,
        "bind": "127.0.0.1:0",
        "public_ip": "127.0.0.1",
        "cert_der": cert.cert,
        "key_der": cert.key,
        "members": members.iter().map(|s| id(*s)).collect::<Vec<_>>(),
    })
}

/// Start `room_id`'s relay on `server`; returns its url.
async fn relay(server: &Server, room_id: &str, cert: &Cert, members: &[u8]) -> String {
    let body = start_body(room_id, cert, members).to_string();
    let (status, reply) = server.call("POST", "/v1/member_relay/start", &body).await;
    assert_eq!(status, 200, "{reply}");
    reply["local_url"].as_str().unwrap().to_string()
}

async fn route(server: &Server, url: &str, cert_der: &str, peers: &[u8]) {
    let peers: Vec<String> = peers.iter().map(|s| id(*s)).collect();
    let body = json!({"routes": [{"relay_url": url, "cert_der": cert_der, "peers": peers}]});
    let (status, reply) = server
        .call("POST", "/v1/member_relay/routes", &body.to_string())
        .await;
    assert_eq!(status, 200, "{reply}");
}

async fn linked(server: &Server, seed: u8) -> bool {
    let (_, reply) = server.call("GET", "/v1/links", "").await;
    let links = reply["links"].as_array().unwrap();
    links.iter().any(|l| l["node_id"] == id(seed))
}

async fn wait_linked(server: &Server, seed: u8) {
    for _ in 0..200 {
        if linked(server, seed).await {
            return;
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    panic!("no link to {seed}");
}

/// Bytes this sidecar's relays have carried.
async fn used_bytes(server: &Server) -> u64 {
    let (_, reply) = server.call("GET", "/v1/member_relay/list", "").await;
    reply["used_bytes"].as_u64().unwrap()
}

/// The nodes connected to the room's relay.
async fn clients(server: &Server, room_id: &str) -> Vec<String> {
    let (_, reply) = server.call("GET", "/v1/member_relay/list", "").await;
    let relays = reply["relays"].as_array().unwrap();
    let entry = relays.iter().find(|r| r["room_id"] == room_id).unwrap();
    serde_json::from_value(entry["clients"].clone()).unwrap()
}

/// `/v1/send` to a node id, with an optional relay hint and no addresses.
async fn send(from: &Server, to: u8, url: Option<&str>) -> (u16, Value) {
    let body = json!({
        "node_id": id(to),
        "relay_url": url,
        "frame": BASE64.encode(b"hi"),
        "timeout_ms": 4000,
    });
    from.call("POST", "/v1/send", &body.to_string()).await
}

/// R (1) relays for itself, A (2) and B (3), and everyone has routes.
async fn room_of_three(cert: &Cert) -> (Server, Server, Server, String) {
    let (r, a, b) = (node(1).await, node(2).await, node(3).await);
    let url = relay(&r, &room(1), cert, &[1, 2, 3]).await;
    route(&r, &url, &cert.cert, &[2, 3]).await;
    route(&a, &url, &cert.cert, &[1, 3]).await;
    route(&b, &url, &cert.cert, &[1, 2]).await;
    (r, a, b, url)
}

#[tokio::test]
async fn members_reach_each_other_through_a_room_relay() {
    let cert = cert();
    let (r, a, _b, _url) = room_of_three(&cert).await;
    wait_linked(&a, 3).await;
    wait_linked(&r, 2).await;
    let before = used_bytes(&r).await;
    for (from, to) in [(&a, 3), (&r, 2)] {
        let (status, reply) = send(from, to, None).await;
        assert_eq!(status, 200, "{reply}");
        assert_eq!(reply["frame"], BASE64.encode(b"re:hi"));
        assert_eq!(reply["path"], "relay");
    }
    let seen = clients(&r, &room(1)).await;
    assert!(seen.contains(&id(2)) && seen.contains(&id(3)), "{seen:?}");
    let used = used_bytes(&r).await;
    assert!(used > before, "{used} after {before}");
    // A restarted relay goes on counting.
    relay(&r, &room(1), &cert, &[1, 2, 3]).await;
    assert!(used_bytes(&r).await >= used);
}

#[tokio::test]
async fn outsiders_are_refused() {
    let (good, other) = (cert(), cert());
    let (r, a) = (node(1).await, node(2).await);
    let url = relay(&r, &room(1), &good, &[1, 2, 4, 5, 6]).await;
    relay(&r, &room(2), &other, &[1, 7]).await;
    // A waits on the relay, so only the dialer's standing can stop a link.
    route(&a, &url, &good.cert, &[1]).await;

    let stranger = node(9).await;
    route(&stranger, &url, &good.cert, &[2]).await;
    let other_member = node(7).await;
    route(&other_member, &url, &good.cert, &[2]).await;
    let wrong_pin = node(4).await;
    route(&wrong_pin, &url, &other.cert, &[2]).await;
    let no_pin = node(5).await;
    let (status, reply) = send(&no_pin, 2, Some(&url)).await;
    assert_eq!(status, 502, "{reply}");

    tokio::time::sleep(NO_LINK_FOR).await;
    for (name, server) in [
        ("stranger", &stranger),
        ("other room's member", &other_member),
        ("wrong pin", &wrong_pin),
        ("no pin", &no_pin),
    ] {
        assert!(!linked(server, 2).await, "{name} got a link");
    }
    let seen = clients(&r, &room(1)).await;
    for seed in [4, 5, 7, 9] {
        assert!(!seen.contains(&id(seed)), "{seed} is a client");
    }
    // The same relay does work for a member with the right pin.
    let member = node(6).await;
    route(&member, &url, &good.cert, &[2]).await;
    wait_linked(&member, 2).await;
}

#[tokio::test]
async fn restart_drops_a_removed_member() {
    let cert = cert();
    let (r, a, b, url) = room_of_three(&cert).await;
    wait_linked(&a, 3).await;
    wait_linked(&b, 1).await;

    // Same port as before, as a real relay has, so the others' links carry on.
    let mut body = start_body(&room(1), &cert, &[1, 2]);
    body["bind"] = json!(url.trim_start_matches("https://"));
    let (status, reply) = r
        .call("POST", "/v1/member_relay/start", &body.to_string())
        .await;
    assert_eq!(status, 200, "{reply}");
    assert_eq!(reply["local_url"], url);

    let (status, reply) = send(&a, 3, Some(&url)).await;
    assert_eq!(status, 502, "{reply}");
    assert!(!clients(&r, &room(1)).await.contains(&id(3)));
    assert_eq!(send(&a, 1, Some(&url)).await.0, 200);
}

#[tokio::test]
async fn bad_requests_are_refused() {
    let server = node(1).await;
    let cert = cert();
    let good = start_body(&room(1), &cert, &[1]);
    let with = |field: &str, value: Value| {
        let mut body = good.clone();
        body[field] = value;
        ("/v1/member_relay/start", body)
    };
    let one_route = |url: &str| {
        let route = json!({"relay_url": url, "cert_der": cert.cert, "peers": []});
        ("/v1/member_relay/routes", json!({"routes": [route]}))
    };
    // A bad route is left out, not an error.
    for url in [
        "https://relay.example:7843",
        "http://127.0.0.1:7843",
        "https://127.0.0.1",
        "https://user@127.0.0.1:7843",
    ] {
        let (path, body) = one_route(url);
        let (status, reply) = server.call("POST", path, &body.to_string()).await;
        assert_eq!((status, reply["routes"].as_u64()), (200, Some(0)), "{url}");
    }
    let cases = [
        with("bind", json!("0.0.0.0:0")),
        with("bind", json!("192.168.1.10:7843")),
        with("cert_der", json!(BASE64.encode(b"junk"))),
        with("extra", json!(1)),
    ];
    for (path, body) in cases {
        let (status, reply) = server.call("POST", path, &body.to_string()).await;
        assert_eq!(status, 400, "{path} {reply}");
    }
    for byte in 1..=4 {
        relay(&server, &room(byte), &cert, &[1]).await;
    }
    let fifth = start_body(&room(5), &cert, &[1]).to_string();
    let (status, reply) = server.call("POST", "/v1/member_relay/start", &fifth).await;
    assert_eq!(status, 409, "{reply}");
}

#[tokio::test]
async fn an_id_that_is_not_a_key_is_skipped_everywhere() {
    // 64 hex characters a room's log would accept.
    let not_a_key = || format!("02{}", "00".repeat(31));
    let server = node(1).await;
    let cert = cert();
    let call = async |path: &str, body: Value| server.call("POST", path, &body.to_string()).await;

    let (status, reply) = server.admit(&[not_a_key(), id(2)], false).await;
    assert_eq!(
        (status, reply["admitted"].as_u64()),
        (200, Some(1)),
        "{reply}"
    );

    let mut body = start_body(&room(1), &cert, &[1]);
    body["members"] = json!([id(1), not_a_key()]);
    let (status, reply) = call("/v1/member_relay/start", body).await;
    assert_eq!(status, 200, "{reply}");
    let list = server.call("GET", "/v1/member_relay/list", "").await.1;
    assert_eq!(list["relays"][0]["members"], 1);

    let mut body = start_body(&room(2), &cert, &[]);
    body["members"] = json!([not_a_key()]); // nothing left: an empty set, not an error
    let (status, reply) = call("/v1/member_relay/start", body).await;
    assert_eq!(status, 200, "{reply}");

    let url = reply["local_url"].clone();
    let route = |peers: Value| json!({"relay_url": url, "cert_der": cert.cert, "peers": peers});
    let routes = json!([route(json!([not_a_key(), id(2)])), route(json!(["junk"]))]);
    let (status, reply) = call("/v1/member_relay/routes", json!({ "routes": routes })).await;
    assert_eq!(
        (status, reply["routes"].as_u64()),
        (200, Some(1)),
        "{reply}"
    );
    assert_eq!(server.admit(&["junk".to_string()], false).await.0, 400); // still refused
}

#[tokio::test]
async fn a_dead_relay_does_not_hold_up_another() {
    // Accepts connections and never answers.
    let black_hole = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    let dead = format!("https://{}", black_hole.local_addr().unwrap());
    let cert = cert();
    let (a, b) = (node(2).await, node(3).await);
    let url = relay(&b, &room(1), &cert, &[2, 3]).await;
    route(&b, &url, &cert.cert, &[2]).await;
    let absent: Vec<String> = (30..90).map(id).collect();
    let routes = json!({"routes": [
        {"relay_url": dead, "cert_der": cert.cert, "peers": absent},
        {"relay_url": url, "cert_der": cert.cert, "peers": [id(3)]},
    ]});
    let routes = routes.to_string();
    let set = a.call("POST", "/v1/member_relay/routes", &routes).await;
    assert_eq!(set.0, 200, "{}", set.1);
    let start = std::time::Instant::now();
    wait_linked(&a, 3).await;
    assert!(start.elapsed() < NO_LINK_FOR, "{:?}", start.elapsed());
}
