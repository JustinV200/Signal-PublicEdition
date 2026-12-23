//! Control API boundary tests: bad requests get no reply, bad bodies get 400.

mod common;

use common::{raw, spawn_server, start_body};
use data_encoding::HEXLOWER;
use iroh::SecretKey;
use serde_json::json;

#[tokio::test]
async fn bad_requests_get_no_reply() {
    let server = spawn_server().await;
    let auth = format!("Authorization: Bearer {}\r\n", server.token);
    let short = &server.token[..63];
    let long_line = format!("GET /{} HTTP/1.1\r\n{auth}\r\n", "a".repeat(9 * 1024));
    let many_headers = format!(
        "GET /v1/status HTTP/1.1\r\n{auth}{}\r\n",
        "X-A: b\r\n".repeat(51)
    );
    let cases: Vec<(&str, String)> = vec![
        ("no auth", "GET /v1/status HTTP/1.1\r\n\r\n".into()),
        (
            "wrong token",
            format!(
                "GET /v1/status HTTP/1.1\r\nAuthorization: Bearer {}\r\n\r\n",
                "0".repeat(64)
            ),
        ),
        (
            "short token",
            format!("GET /v1/status HTTP/1.1\r\nAuthorization: Bearer {short}\r\n\r\n"),
        ),
        ("http/1.0", format!("GET /v1/status HTTP/1.0\r\n{auth}\r\n")),
        ("long line", long_line),
        ("51 headers", many_headers),
        (
            "huge body",
            format!("POST /v1/hello HTTP/1.1\r\n{auth}Content-Length: 70000\r\n\r\n"),
        ),
    ];
    for (name, request) in cases {
        assert!(
            raw(server.port, request.as_bytes()).await.is_empty(),
            "{name} got a reply"
        );
    }
    // After good auth, a bad body is a 400 (not a silent close).
    assert_eq!(server.call("POST", "/v1/start", "not json").await.0, 400);
    assert_eq!(server.call("GET", "/v1/nope", "").await.0, 404);
}

#[tokio::test]
async fn start_validation_table() {
    let server = spawn_server().await;
    let good_key = HEXLOWER.encode(&[7u8; 32]);
    let mut cases = vec![
        start_body(&good_key[..63], b"h"),
        start_body(&HEXLOWER.encode(&[0xab; 32]).to_uppercase(), b"h"),
        start_body(&"zz".repeat(32), b"h"),
        start_body(&good_key, b""),
        start_body(&good_key, &vec![1u8; 16385]),
    ];
    for (mode, urls) in [
        ("public", vec!["https://r.example"]),
        ("custom", vec![]),
        ("custom", vec!["http://r.example"]),
        ("custom", vec!["https://r.example"; 9]),
    ] {
        let mut body = start_body(&good_key, b"h");
        body["relays"] = json!({"mode": mode, "urls": urls});
        cases.push(body);
    }
    let mut extra = start_body(&good_key, b"h");
    extra["surprise"] = json!(1);
    cases.push(extra);
    for body in cases {
        assert_eq!(
            server.call("POST", "/v1/start", &body.to_string()).await.0,
            400,
            "{body}"
        );
    }

    let hello = json!({"node_id": SecretKey::from_bytes(&[9u8; 32]).public().to_string()});
    assert_eq!(
        server.call("POST", "/v1/hello", &hello.to_string()).await.0,
        409
    );
    let (status, reply) = server.start(7, b"h").await;
    let expected = SecretKey::from_bytes(&[7u8; 32]).public().to_string();
    assert_eq!(
        (status, reply["node_id"].as_str()),
        (200, Some(expected.as_str()))
    );
    assert_eq!(server.start(7, b"h").await.0, 409);
}
