//! Two sidecars on loopback swap hellos; oversize hellos are dropped.

mod common;

use std::time::Duration;

use common::{Server, spawn_server};
use data_encoding::BASE64;
use iroh::{Endpoint, EndpointAddr, RelayMode, SecretKey, endpoint::presets};
use serde_json::{Value, json};

const ALPN: &[u8] = b"signal/rooms/hello/0";

fn node_id(seed: u8) -> String {
    SecretKey::from_bytes(&[seed; 32]).public().to_string()
}

/// The seen peers, waiting briefly for at least `want` (the acceptor records
/// a moment after the dialer finishes).
async fn peers_of(server: &Server, want: usize) -> Vec<Value> {
    let mut peers = Vec::new();
    for _ in 0..50 {
        peers = server.call("GET", "/v1/peers", "").await.1["peers"]
            .as_array()
            .unwrap()
            .clone();
        if peers.len() >= want {
            break;
        }
        tokio::time::sleep(Duration::from_millis(100)).await;
    }
    peers
}

#[tokio::test]
async fn hello_round_trip_records_dialer() {
    let (a, b) = (spawn_server().await, spawn_server().await);
    assert_eq!(a.start(1, b"A").await.0, 200);
    assert_eq!(b.start(2, b"B").await.0, 200);
    let body = json!({"node_id": node_id(2), "addrs": b.direct_addrs().await});
    let (status, reply) = a.call("POST", "/v1/hello", &body.to_string()).await;
    assert_eq!(status, 200, "{reply}");
    assert_eq!(reply["remote_node_id"], node_id(2));
    assert_eq!(reply["hello"], BASE64.encode(b"B"));
    assert_eq!(reply["kx"], "X25519MLKEM768");
    assert_eq!(reply["path"], "direct");
    let peers = peers_of(&b, 1).await;
    assert_eq!(peers[0]["node_id"], node_id(1));
    assert_eq!(peers[0]["hello"], BASE64.encode(b"A"));
    // The label is refreshed from the live connection when listed. Loopback
    // can't tell this from the value recorded at accept time (always direct);
    // it only guards that the live lookup doesn't break the field.
    assert_eq!(peers[0]["path"], "direct");
}

#[tokio::test]
async fn oversize_hello_is_dropped() {
    let (a, b) = (spawn_server().await, spawn_server().await);
    // Boundary: a 16384-byte hello is accepted.
    assert_eq!(a.start(1, &vec![9u8; 16384]).await.0, 200);
    assert_eq!(b.start(2, b"B").await.0, 200);
    let addrs = b.direct_addrs().await;
    let body = json!({"node_id": node_id(2), "addrs": addrs});
    assert_eq!(a.call("POST", "/v1/hello", &body.to_string()).await.0, 200);
    assert_eq!(peers_of(&b, 1).await.len(), 1);

    // One byte over: B hangs up and records nothing.
    let rogue = Endpoint::builder(presets::Minimal)
        .relay_mode(RelayMode::Disabled)
        .clear_ip_transports()
        .bind_addr("127.0.0.1:0")
        .unwrap()
        .secret_key(SecretKey::from_bytes(&[3u8; 32]))
        .bind()
        .await
        .unwrap();
    let target = EndpointAddr::new(SecretKey::from_bytes(&[2u8; 32]).public())
        .with_ip_addr(addrs[0].as_str().unwrap().parse().unwrap());
    let conn = rogue.connect(target, ALPN).await.unwrap();
    let (mut send, _recv) = conn.open_bi().await.unwrap();
    send.write_all(&vec![1u8; 16385]).await.unwrap();
    send.finish().unwrap();
    tokio::time::timeout(Duration::from_secs(5), conn.closed())
        .await
        .unwrap();
    assert_eq!(peers_of(&b, 1).await.len(), 1, "rogue was recorded");
}
