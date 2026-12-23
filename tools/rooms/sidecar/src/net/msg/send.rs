//! Outbound requests: reuse or dial a link, send one frame on a fresh bi
//! stream and read the reply from the same stream.
//!
//! Delivery is at most twice: if a *reused* link turns out dead we redial once
//! and send again, so frames must be idempotent.

use data_encoding::BASE64;
use iroh::endpoint::{Connection, ConnectionError, ReadError, ReadToEndError, WriteError};

use super::serve::adopt;
use super::{MSG_ALPN, MsgCtx, code_words};
use crate::api_msg::{MAX_FRAME_BYTES, SendJob, SendReply};
use crate::api_types::{ApiError, PeerTarget};
use crate::net::link_info::{kx_name, selected_path_and_rtt};

/// Why one request attempt failed.
enum Fail {
    /// The link itself is gone (worth one redial when it was a reused link).
    Lost(ConnectionError),
    /// Anything else, already in plain words.
    Other(ApiError),
}

impl Fail {
    fn into_api(self) -> ApiError {
        match self {
            Fail::Lost(error) => ApiError::network(close_words(&error)),
            Fail::Other(error) => error,
        }
    }
}

fn close_words(error: &ConnectionError) -> String {
    match error {
        ConnectionError::ApplicationClosed(close) => {
            code_words(close.error_code.into_inner()).to_string()
        }
        other => format!("peer link lost: {other}"),
    }
}

/// Send one frame to `job.target` and return the peer's reply.
/// The whole call is bounded by `job.timeout`; every failure is a 502.
pub async fn send(ctx: &MsgCtx, job: SendJob) -> Result<SendReply, ApiError> {
    tokio::time::timeout(job.timeout, attempt(ctx, &job))
        .await
        .map_err(|_| ApiError::network("send timed out"))?
}

async fn attempt(ctx: &MsgCtx, job: &SendJob) -> Result<SendReply, ApiError> {
    let (conn, reused) = link_to(ctx, &job.target).await?;
    let (conn, outcome) = match request(&conn, &job.frame).await {
        Err(Fail::Lost(_)) if reused => {
            // The link died while idle; drop it and retry once on a fresh one.
            ctx.conns.remove(conn.stable_id());
            let (fresh, _) = dial(ctx, &job.target).await?;
            let outcome = request(&fresh, &job.frame).await;
            (fresh, outcome)
        }
        outcome => (conn, outcome),
    };
    let reply = outcome.map_err(Fail::into_api)?;
    ctx.conns.touch(conn.stable_id());
    Ok(SendReply {
        frame: BASE64.encode(&reply),
        path: selected_path_and_rtt(&conn).map_or("relay", |p| p.0),
        kx: kx_name(&conn),
    })
}

/// A live link to the target: the existing one, else a new dial.
async fn link_to(ctx: &MsgCtx, target: &PeerTarget) -> Result<(Connection, bool), ApiError> {
    match ctx.conns.get(&target.node_id) {
        Some(conn) => Ok((conn, true)),
        None => dial(ctx, target).await,
    }
}

async fn dial(ctx: &MsgCtx, target: &PeerTarget) -> Result<(Connection, bool), ApiError> {
    let conn = ctx
        .endpoint
        .connect(target.to_addr(), MSG_ALPN)
        .await
        .map_err(|e| ApiError::network(format!("couldn't connect to peer: {e}")))?;
    if !adopt(ctx, conn.clone(), "out") {
        return Err(ApiError::network(code_words(super::CODE_BUSY.into())));
    }
    Ok((conn, false))
}

/// One request on a new stream: write, finish, read the whole reply.
async fn request(conn: &Connection, frame: &[u8]) -> Result<Vec<u8>, Fail> {
    let (mut send, mut recv) = conn.open_bi().await.map_err(Fail::Lost)?;
    send.write_all(frame).await.map_err(write_fail)?;
    send.finish()
        .map_err(|_| Fail::Other(ApiError::network("peer closed the stream")))?;
    let reply = recv.read_to_end(MAX_FRAME_BYTES).await.map_err(read_fail)?;
    if reply.is_empty() {
        return Err(Fail::Other(ApiError::network("peer sent an empty reply")));
    }
    Ok(reply)
}

/// One request on a fresh link, with failures already in plain words (used by
/// the rendezvous dial, which never reuses or stores a link).
pub(crate) async fn request_once(conn: &Connection, frame: &[u8]) -> Result<Vec<u8>, ApiError> {
    request(conn, frame).await.map_err(Fail::into_api)
}

fn write_fail(error: WriteError) -> Fail {
    match error {
        WriteError::ConnectionLost(lost) => Fail::Lost(lost),
        WriteError::Stopped(code) => Fail::Other(ApiError::network(code_words(code.into_inner()))),
        other => Fail::Other(ApiError::network(format!("send failed: {other}"))),
    }
}

fn read_fail(error: ReadToEndError) -> Fail {
    match error {
        ReadToEndError::TooLong => Fail::Other(ApiError::network("peer reply too large")),
        ReadToEndError::Read(ReadError::ConnectionLost(lost)) => Fail::Lost(lost),
        ReadToEndError::Read(ReadError::Reset(code)) => {
            Fail::Other(ApiError::network(code_words(code.into_inner())))
        }
        ReadToEndError::Read(other) => {
            Fail::Other(ApiError::network(format!("read failed: {other}")))
        }
    }
}
