//! Shared test helpers: run the real control server on a test listener
//! (hermetic `NetMode::LoopbackOnly`) and talk to it over raw TCP.
// Each test binary uses a different subset of these helpers.
#![allow(dead_code)]

use std::sync::Arc;

use data_encoding::{BASE64, HEXLOWER};
use serde_json::{Value, json};
use signal_iroh_sidecar::app::{App, NetMode};
use signal_iroh_sidecar::control::serve;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio::task::JoinHandle;

/// A running test server: its port, token and the `App` behind it.
#[derive(Clone)]
pub struct Server {
    pub port: u16,
    pub token: String,
    pub app: Arc<App>,
}

/// Start the control server on 127.0.0.1:0 with a fresh token.
pub async fn spawn_server() -> Server {
    spawn_server_in(NetMode::LoopbackOnly).await
}

/// `spawn_server` on the given test network.
pub async fn spawn_server_in(mode: NetMode) -> Server {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let token = signal_iroh_sidecar::token::new_token();
    let app = Arc::new(App::new(token.clone(), mode));
    tokio::spawn(serve(listener, app.clone()));
    Server { port, token, app }
}

/// Send raw bytes and return everything the server sends before closing.
pub async fn raw(port: u16, bytes: &[u8]) -> Vec<u8> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).await.unwrap();
    let _ = stream.write_all(bytes).await;
    let mut out = Vec::new();
    let _ = stream.read_to_end(&mut out).await;
    out
}

impl Server {
    /// An authenticated request; returns (status, JSON body).
    pub async fn call(&self, method: &str, path: &str, body: &str) -> (u16, Value) {
        let request = format!(
            "{method} {path} HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {}\r\nContent-Length: {}\r\n\r\n{body}",
            self.token,
            body.len()
        );
        let reply = String::from_utf8(raw(self.port, request.as_bytes()).await).unwrap();
        let status = reply[9..12].parse().unwrap();
        let json = reply.split_once("\r\n\r\n").map_or(Value::Null, |(_, b)| {
            serde_json::from_str(b).unwrap_or(Value::Null)
        });
        (status, json)
    }

    /// POST /v1/start with a seed byte repeated 32 times and the given hello.
    pub async fn start(&self, seed: u8, hello: &[u8]) -> (u16, Value) {
        let body = start_body(&HEXLOWER.encode(&[seed; 32]), hello);
        self.call("POST", "/v1/start", &body.to_string()).await
    }

    /// The direct addresses from `/v1/status`.
    pub async fn direct_addrs(&self) -> Value {
        self.call("GET", "/v1/status", "").await.1["direct_addrs"].clone()
    }

    /// POST /v1/admit.
    pub async fn admit(&self, ids: &[String], hello_open: bool) -> (u16, Value) {
        let body = json!({"node_ids": ids, "hello_open": hello_open});
        self.call("POST", "/v1/admit", &body.to_string()).await
    }

    /// POST /v1/send of `frame` to `to` (id and direct addresses from its status).
    pub async fn send(&self, to: &Server, frame: &[u8], timeout_ms: u64) -> (u16, Value) {
        let node_id = to.call("GET", "/v1/status", "").await.1["node_id"].clone();
        let body = json!({
            "node_id": node_id,
            "addrs": to.direct_addrs().await,
            "frame": BASE64.encode(frame),
            "timeout_ms": timeout_ms,
        });
        self.call("POST", "/v1/send", &body.to_string()).await
    }

    /// POST /v1/rendezvous/open with `[seed; 32]` as the key.
    pub async fn open_rendezvous(&self, seed: u8, ttl_s: u64) -> (u16, Value) {
        let body = json!({"secret_key": HEXLOWER.encode(&[seed; 32]), "ttl_s": ttl_s});
        self.call("POST", "/v1/rendezvous/open", &body.to_string())
            .await
    }

    /// POST /v1/rendezvous/dial of `frame` to a rendezvous node id.
    pub async fn dial_rendezvous(
        &self,
        node_id: &Value,
        addrs: &Value,
        frame: &[u8],
    ) -> (u16, Value) {
        let body = json!({
            "node_id": node_id,
            "addrs": addrs,
            "frame": BASE64.encode(frame),
            "timeout_ms": 5000,
        });
        self.call("POST", "/v1/rendezvous/dial", &body.to_string())
            .await
    }
}

/// Answer every inbox request on `server` with `b"re:" + frame`, until aborted.
pub fn spawn_echo(server: &Server) -> JoinHandle<()> {
    let server = server.clone();
    tokio::spawn(async move {
        loop {
            let (_, item) = server
                .call("POST", "/v1/inbox/next", r#"{"wait_ms":1000}"#)
                .await;
            let Some(frame) = item["frame"].as_str() else {
                continue;
            };
            let mut reply = b"re:".to_vec();
            reply.extend(BASE64.decode(frame.as_bytes()).unwrap());
            let body = json!({"id": item["id"], "frame": BASE64.encode(&reply)});
            server
                .call("POST", "/v1/inbox/reply", &body.to_string())
                .await;
        }
    })
}

/// A valid `/v1/start` body for the given key text and hello.
pub fn start_body(key_hex: &str, hello: &[u8]) -> Value {
    json!({
        "endpoint_secret_key": key_hex,
        "relays": {"mode": "public", "urls": []},
        "relay_only": false,
        "hello": BASE64.encode(hello),
    })
}
