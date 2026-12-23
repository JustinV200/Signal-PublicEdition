//! Rendezvous endpoints on loopback: a stranger reaches one with no admission,
//! its requests arrive tagged `via: "pair"`, and the open/size/ttl limits hold.
//! All hermetic.

mod common;

use std::sync::{Arc, Mutex};
use std::time::Duration;

use common::{Server, spawn_server};
use data_encoding::BASE64;
use iroh::{Endpoint, EndpointAddr, RelayMode, SecretKey, endpoint::presets};
use serde_json::{Value, json};
use tokio::task::JoinHandle;

const PAIR_ALPN: &[u8] = b"signal/rooms/pair/0";
const MAX_PAIR_FRAME: usize = 32 * 1024;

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

/// Answer every inbox item with `b"re:" + frame`, keeping each item seen.
fn spawn_recorder(server: &Server) -> (Arc<Mutex<Vec<Value>>>, JoinHandle<()>) {
    let (server, seen) = (server.clone(), Arc::new(Mutex::new(Vec::new())));
    let log = seen.clone();
    let task = tokio::spawn(async move {
        loop {
            let (_, item) = server
                .call("POST", "/v1/inbox/next", r#"{"wait_ms":1000}"#)
                .await;
            let Some(frame) = item["frame"].as_str() else {
                continue;
            };
            let mut reply = b"re:".to_vec();
            reply.extend(BASE64.decode(frame.as_bytes()).unwrap());
            log.lock().unwrap().push(item.clone());
            let body = json!({"id": item["id"], "frame": BASE64.encode(&reply)});
            server
                .call("POST", "/v1/inbox/reply", &body.to_string())
                .await;
        }
    });
    (seen, task)
}

#[tokio::test]
async fn dial_reaches_rendezvous_tagged_pair() {
    let (a, b) = pair().await;
    assert_eq!(a.admit(&[], true).await.0, 200);
    let (status, open) = a.open_rendezvous(9, 60).await;
    assert_eq!(status, 200, "{open}");
    assert_eq!(open["node_id"], node_id(9));
    let (seen, echo) = spawn_recorder(&a);

    let (status, reply) = b
        .dial_rendezvous(&open["node_id"], &open["direct_addrs"], b"hi")
        .await;
    assert_eq!(status, 200, "{reply}");
    assert_eq!(reply["frame"], BASE64.encode(b"re:hi"));
    assert_eq!(reply["kx"], "X25519MLKEM768");
    let seen = seen.lock().unwrap().clone();
    assert_eq!(seen.len(), 1);
    assert_eq!(seen[0]["via"], "pair");
    assert_eq!(seen[0]["rendezvous"], open["node_id"]);
    assert_eq!(seen[0]["node_id"], node_id(2));
    // Nothing was admitted, and the rendezvous didn't open the message door.
    let (status, refused) = b.send(&a, b"x", 3000).await;
    assert_eq!(status, 502, "{refused}");
    assert!(refused["error"].as_str().unwrap().contains("not admitted"));
    echo.abort();
}

#[tokio::test]
async fn ttl_and_close_end_a_rendezvous() {
    let (a, b) = pair().await;
    let (_, open) = a.open_rendezvous(9, 1).await;
    let echo = spawn_recorder(&a).1;
    let (id, addrs) = (&open["node_id"], &open["direct_addrs"]);
    assert_eq!(b.dial_rendezvous(id, addrs, b"hi").await.0, 200);
    tokio::time::sleep(Duration::from_millis(2500)).await;
    assert_eq!(b.dial_rendezvous(id, addrs, b"hi").await.0, 502);

    // The same key opens again, closes once, and refuses dials afterwards.
    let (status, open) = a.open_rendezvous(9, 60).await;
    assert_eq!(status, 200, "{open}");
    let close = json!({"node_id": open["node_id"]}).to_string();
    let first = a.call("POST", "/v1/rendezvous/close", &close).await;
    let second = a.call("POST", "/v1/rendezvous/close", &close).await;
    assert_eq!(
        (first.1["closed"].clone(), second.1["closed"].clone()),
        (json!(true), json!(false))
    );
    let (status, _) = b
        .dial_rendezvous(&open["node_id"], &open["direct_addrs"], b"hi")
        .await;
    assert_eq!(status, 502);
    echo.abort();
}

#[tokio::test]
async fn open_limits_are_enforced() {
    let (a, b) = pair().await;
    let fresh = spawn_server().await;
    assert_eq!(fresh.open_rendezvous(9, 60).await.0, 409, "before start");
    for seed in 10..26 {
        assert_eq!(a.open_rendezvous(seed, 60).await.0, 200);
    }
    assert_eq!(a.open_rendezvous(40, 60).await.0, 409, "17th");
    assert_eq!(a.open_rendezvous(10, 60).await.0, 409, "duplicate");
    assert_eq!(a.open_rendezvous(1, 60).await.0, 400, "own key");
    assert_eq!(a.open_rendezvous(9, 0).await.0, 400);
    assert_eq!(a.open_rendezvous(9, 86_401).await.0, 400);
    let big = vec![1u8; MAX_PAIR_FRAME + 1];
    let (status, _) = b
        .dial_rendezvous(&json!(node_id(9)), &json!([]), &big)
        .await;
    assert_eq!(status, 400);
}

#[tokio::test]
async fn oversize_pair_request_closes_link() {
    let (a, _b) = pair().await;
    let (_, open) = a.open_rendezvous(9, 60).await;
    let rogue = Endpoint::builder(presets::Minimal)
        .relay_mode(RelayMode::Disabled)
        .clear_ip_transports()
        .bind_addr("127.0.0.1:0")
        .unwrap()
        .secret_key(SecretKey::from_bytes(&[3u8; 32]))
        .bind()
        .await
        .unwrap();
    let target = EndpointAddr::new(SecretKey::from_bytes(&[9u8; 32]).public())
        .with_ip_addr(open["direct_addrs"][0].as_str().unwrap().parse().unwrap());
    let conn = rogue.connect(target, PAIR_ALPN).await.unwrap();
    let (mut send, _recv) = conn.open_bi().await.unwrap();
    // The write may fail once the link closes; either way it must close.
    let _ = send.write_all(&vec![1u8; MAX_PAIR_FRAME + 1]).await;
    let _ = send.finish();
    tokio::time::timeout(Duration::from_secs(5), conn.closed())
        .await
        .expect("link should be closed");
    let (status, item) = a.call("POST", "/v1/inbox/next", r#"{"wait_ms":200}"#).await;
    assert_eq!((status, item), (200, json!({})));
}
