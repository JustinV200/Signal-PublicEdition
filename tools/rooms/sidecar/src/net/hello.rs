//! The hello exchange over iroh: dial a peer and swap blobs, and accept dialers.
//! The sidecar never inspects a hello; Python verifies it.

use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use data_encoding::BASE64;
use iroh::Endpoint;
use iroh::endpoint::Connection;

use super::endpoint::HELLO_ALPN;
use super::link_info::{kx_name, path_and_rtt};
use super::msg::admit::Admission;
use super::peers::SeenPeers;
use crate::api_types::{ApiError, HelloReply, MAX_HELLO_BYTES, PeerEntry, PeerTarget};

/// Whole dialer exchange budget.
const HELLO_TIMEOUT: Duration = Duration::from_secs(30);
/// QUIC close code: bad hello.
const CLOSE_BAD_HELLO: u32 = 1;
/// QUIC close code: hellos are closed to this node.
const CLOSE_NOT_ADMITTED: u32 = 4;

/// Dial `target`, swap hellos, and report the link. Errors are 502s.
///
/// `relay_only` skips the wait for a direct path (there will never be one).
pub async fn dial_hello(
    endpoint: &Endpoint,
    target: PeerTarget,
    own_hello: &[u8],
    relay_only: bool,
) -> Result<HelloReply, ApiError> {
    tokio::time::timeout(
        HELLO_TIMEOUT,
        exchange(endpoint, target, own_hello, relay_only),
    )
    .await
    .map_err(|_| ApiError::network("hello timed out"))?
}

async fn exchange(
    endpoint: &Endpoint,
    target: PeerTarget,
    own_hello: &[u8],
    relay_only: bool,
) -> Result<HelloReply, ApiError> {
    let conn = endpoint
        .connect(target.to_addr(), HELLO_ALPN)
        .await
        .map_err(|e| ApiError::network(format!("couldn't connect to peer: {e}")))?;
    let fail = |e: &dyn std::fmt::Display| ApiError::network(format!("hello exchange failed: {e}"));
    let (mut send, mut recv) = conn.open_bi().await.map_err(|e| fail(&e))?;
    send.write_all(own_hello).await.map_err(|e| fail(&e))?;
    send.finish().map_err(|e| fail(&e))?;
    let theirs = recv
        .read_to_end(MAX_HELLO_BYTES)
        .await
        .map_err(|e| fail(&e))?;
    if theirs.is_empty() {
        return Err(ApiError::network("peer sent an empty hello"));
    }
    let (path, rtt_ms) = path_and_rtt(&conn, !relay_only).await;
    let reply = HelloReply {
        remote_node_id: conn.remote_id().to_string(),
        hello: BASE64.encode(&theirs),
        rtt_ms,
        path,
        kx: kx_name(&conn),
    };
    conn.close(0u32.into(), b"bye");
    Ok(reply)
}

/// Handle one dialer: refuse it when hellos are closed to it, else read its
/// hello, send ours, record it, wait for it to hang up.
pub(crate) async fn answer(
    conn: &Connection,
    hello: &[u8],
    peers: &Mutex<SeenPeers>,
    admission: &Admission,
) {
    if !admission.may_hello(&conn.remote_id()) {
        return conn.close(CLOSE_NOT_ADMITTED.into(), b"not admitted");
    }
    let Ok((mut send, mut recv)) = conn.accept_bi().await else {
        return;
    };
    let theirs = match recv.read_to_end(MAX_HELLO_BYTES).await {
        Ok(bytes) if !bytes.is_empty() => bytes,
        _ => return conn.close(CLOSE_BAD_HELLO.into(), b"bad hello"),
    };
    if send.write_all(hello).await.is_err() || send.finish().is_err() {
        return;
    }
    let (path, _) = path_and_rtt(conn, false).await;
    let entry = PeerEntry {
        node_id: conn.remote_id().to_string(),
        hello: BASE64.encode(&theirs),
        seen_at: SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0, |d| d.as_secs()),
        path,
        kx: kx_name(conn),
    };
    if let Ok(mut seen) = peers.lock() {
        seen.record(entry, conn.weak_handle());
    }
    // Keep the connection open until the dialer has read our hello and closed.
    conn.closed().await;
}
