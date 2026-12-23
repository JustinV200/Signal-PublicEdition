//! The joiner's side: dial a rendezvous node id on the pairing ALPN from the
//! main endpoint (so the inviter sees the joiner's real node id), send one
//! frame, return the reply. A fresh link per call, never stored.

use data_encoding::BASE64;
use iroh::Endpoint;

use super::PAIR_ALPN;
use crate::api_msg::{SendJob, SendReply};
use crate::api_types::ApiError;
use crate::net::link_info::{kx_name, selected_path_and_rtt};
use crate::net::msg::send::request_once;

/// Dial `job.target` on `PAIR_ALPN`, send `job.frame`, return the reply.
/// Bounded by `job.timeout`; every failure is a 502.
pub async fn dial(endpoint: &Endpoint, job: SendJob) -> Result<SendReply, ApiError> {
    tokio::time::timeout(job.timeout, attempt(endpoint, &job))
        .await
        .map_err(|_| ApiError::network("dial timed out"))?
}

async fn attempt(endpoint: &Endpoint, job: &SendJob) -> Result<SendReply, ApiError> {
    let conn = endpoint
        .connect(job.target.to_addr(), PAIR_ALPN)
        .await
        .map_err(|e| ApiError::network(format!("couldn't reach the rendezvous: {e}")))?;
    let reply = request_once(&conn, &job.frame).await;
    let result = reply.map(|reply| SendReply {
        frame: BASE64.encode(&reply),
        path: selected_path_and_rtt(&conn).map_or("relay", |p| p.0),
        kx: kx_name(&conn),
    });
    conn.close(0u32.into(), b"done");
    result
}
