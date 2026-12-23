//! Two sidecars on loopback carry message frames: replies from Python, link
//! reuse, admission, the frame cap and idle close. All hermetic.

mod common;

use std::time::Duration;

use common::{Server, spawn_echo, spawn_server};
use data_encoding::BASE64;
use iroh::{Endpoint, EndpointAddr, RelayMode, SecretKey, endpoint::presets};
use serde_json::{Value, json};

const MSG_ALPN: &[u8] = b"signal/rooms/msg/0";
const MAX_FRAME: usize = 1 << 20;

fn node_id(seed: u8) -> String {
    SecretKey::from_bytes(&[seed; 32]).public().to_string()
}

/// Two started servers with seeds 1 and 2.
async fn pair() -> (Server, Server) {
    let (a, b) = (spawn_server().await, spawn_server().await);
    assert_eq!(a.start(1, b"A").await.0, 200);
    assert_eq!(b.start(2, b"B").await.0, 200);
    (a, b)
}

async fn links(server: &Server) -> Vec<Value> {
    let (_, reply) = server.call("GET", "/v1/links", "").await;
    reply["links"].as_array().unwrap().clone()
}

/// True when the server's inbox has nothing for Python.
async fn inbox_is_empty(server: &Server) -> bool {
    let (status, item) = server
        .call("POST", "/v1/inbox/next", r#"{"wait_ms":200}"#)
        .await;
    status == 200 && item == json!({})
}

fn error_of(reply: &Value) -> &str {
    reply["error"].as_str().unwrap_or_default()
}

#[tokio::test]
async fn send_gets_python_reply_and_reuses_link() {
    let (a, b) = pair().await;
    assert_eq!(b.admit(&[node_id(1)], true).await.0, 200);
    let echo = spawn_echo(&b);
    for _ in 0..2 {
        let (status, reply) = a.send(&b, b"hi", 5000).await;
        assert_eq!(status, 200, "{reply}");
        assert_eq!(reply["frame"], BASE64.encode(b"re:hi"));
        assert_eq!(reply["kx"], "X25519MLKEM768");
    }
    let (a_links, b_links) = (links(&a).await, links(&b).await);
    assert_eq!(a_links.len(), 1, "second send should reuse the link");
    assert_eq!(a_links[0]["dir"], "out");
    assert_eq!(a_links[0]["node_id"], node_id(2));
    assert_eq!((b_links.len(), b_links[0]["dir"].clone()), (1, json!("in")));
    echo.abort();
}

#[tokio::test]
async fn unadmitted_node_gets_nothing() {
    let (a, b) = pair().await;
    // B admits nobody: the link is closed and nothing reaches the inbox.
    let (status, reply) = a.send(&b, b"hi", 5000).await;
    assert_eq!(status, 502, "{reply}");
    assert!(error_of(&reply).contains("not admitted"), "{reply}");
    assert!(inbox_is_empty(&b).await);

    // A admits B, so B's link to A works; A's request on that same link is
    // still refused by B, which hasn't admitted A.
    assert_eq!(a.admit(&[node_id(2)], true).await.0, 200);
    let echo = spawn_echo(&a);
    assert_eq!(b.send(&a, b"yo", 5000).await.0, 200);
    let (status, reply) = a.send(&b, b"hi", 5000).await;
    assert_eq!(status, 502, "{reply}");
    assert!(error_of(&reply).contains("not admitted"), "{reply}");
    assert!(inbox_is_empty(&b).await);
    echo.abort();

    // With hellos closed, an unadmitted dialer gets no hello and isn't recorded.
    assert_eq!(b.admit(&[], false).await.0, 200);
    let hello = json!({"node_id": node_id(2), "addrs": b.direct_addrs().await});
    let (status, _) = a.call("POST", "/v1/hello", &hello.to_string()).await;
    assert_eq!(status, 502);
    tokio::time::sleep(Duration::from_millis(300)).await;
    let (_, peers) = b.call("GET", "/v1/peers", "").await;
    assert!(peers["peers"].as_array().unwrap().is_empty());
    assert_eq!(b.admit(&[node_id(1)], false).await.0, 200);
    assert_eq!(a.call("POST", "/v1/hello", &hello.to_string()).await.0, 200);
}

#[tokio::test]
async fn oversize_frame_closes_link() {
    let (a, b) = pair().await;
    assert_eq!(b.admit(&[node_id(3)], true).await.0, 200);
    let rogue = Endpoint::builder(presets::Minimal)
        .relay_mode(RelayMode::Disabled)
        .clear_ip_transports()
        .bind_addr("127.0.0.1:0")
        .unwrap()
        .secret_key(SecretKey::from_bytes(&[3u8; 32]))
        .bind()
        .await
        .unwrap();
    let addrs = b.direct_addrs().await;
    let target = EndpointAddr::new(SecretKey::from_bytes(&[2u8; 32]).public())
        .with_ip_addr(addrs[0].as_str().unwrap().parse().unwrap());
    let conn = rogue.connect(target, MSG_ALPN).await.unwrap();
    let (mut send, _recv) = conn.open_bi().await.unwrap();
    // The write may fail once B closes the link; either way the link must close.
    let _ = send.write_all(&vec![1u8; MAX_FRAME + 1]).await;
    let _ = send.finish();
    tokio::time::timeout(Duration::from_secs(5), conn.closed())
        .await
        .expect("link should be closed");
    assert!(inbox_is_empty(&b).await);
    // The same cap applies to /v1/send before anything is dialed.
    let (status, _) = a.send(&b, &vec![1u8; MAX_FRAME + 1], 5000).await;
    assert_eq!(status, 400);
}

#[tokio::test]
async fn idle_link_closes_and_redials() {
    let (a, b) = pair().await;
    assert_eq!(b.admit(&[node_id(1)], true).await.0, 200);
    let echo = spawn_echo(&b);
    assert_eq!(a.send(&b, b"one", 5000).await.0, 200);
    assert_eq!(a.app.close_idle_links(Duration::ZERO).await, 1);
    assert!(links(&a).await.is_empty());
    let (status, reply) = a.send(&b, b"two", 5000).await;
    assert_eq!(status, 200, "{reply}");
    assert_eq!(links(&a).await.len(), 1);
    echo.abort();
}

#[tokio::test]
async fn ninth_open_stream_on_a_link_cannot_open() {
    let (_a, b) = pair().await;
    assert_eq!(b.admit(&[node_id(3)], true).await.0, 200);
    let rogue = Endpoint::builder(presets::Minimal)
        .relay_mode(RelayMode::Disabled)
        .clear_ip_transports()
        .bind_addr("127.0.0.1:0")
        .unwrap()
        .secret_key(SecretKey::from_bytes(&[3u8; 32]))
        .bind()
        .await
        .unwrap();
    let addrs = b.direct_addrs().await;
    let target = EndpointAddr::new(SecretKey::from_bytes(&[2u8; 32]).public())
        .with_ip_addr(addrs[0].as_str().unwrap().parse().unwrap());
    let conn = rogue.connect(target, MSG_ALPN).await.unwrap();
    // Eight streams that never finish stay open (the receiver is still reading them).
    let mut open = Vec::new();
    for _ in 0..8 {
        let (mut send, recv) = conn.open_bi().await.unwrap();
        send.write_all(b"x").await.unwrap();
        open.push((send, recv));
    }
    let ninth = tokio::time::timeout(Duration::from_millis(500), conn.open_bi()).await;
    assert!(ninth.is_err(), "a ninth stream should be refused credit");
}
