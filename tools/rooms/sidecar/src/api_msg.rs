//! Request and reply shapes of the message-transport routes (`/v1/send`,
//! `/v1/inbox/*`, `/v1/admit`, `/v1/links`) plus their validation.
//! The sidecar never parses a frame: frames are opaque base64 here.

use std::collections::HashSet;
use std::time::Duration;

use data_encoding::BASE64;
use iroh::PublicKey;
use serde::{Deserialize, Serialize};

use crate::api_types::{ApiError, PeerTarget, parse_target};

/// Largest frame in either direction, in decoded bytes.
pub const MAX_FRAME_BYTES: usize = 1 << 20;
/// `/v1/send` timeout when the caller gives none.
const DEFAULT_SEND_TIMEOUT_MS: u64 = 15_000;
/// Longest `/v1/send` timeout.
const MAX_SEND_TIMEOUT_MS: u64 = 30_000;
/// Longest `/v1/inbox/next` wait.
const MAX_WAIT_MS: u64 = 25_000;
/// Most node ids one `/v1/admit` may carry (keeps the body under 64 KiB).
const MAX_ADMITTED: usize = 512;

/// Decode a standard-base64 frame of 1..=`MAX_FRAME_BYTES` bytes.
pub fn decode_frame(text: &str) -> Result<Vec<u8>, ApiError> {
    BASE64
        .decode(text.as_bytes())
        .ok()
        .filter(|bytes| (1..=MAX_FRAME_BYTES).contains(&bytes.len()))
        .ok_or_else(|| ApiError::bad("frame must be base64 of 1..=1048576 bytes"))
}

/// Body of `POST /v1/send`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SendRequest {
    node_id: String,
    relay_url: Option<String>,
    addrs: Option<Vec<String>>,
    frame: String,
    timeout_ms: Option<u64>,
}

/// A validated send.
pub struct SendJob {
    /// Peer to dial (or reuse a link to).
    pub target: PeerTarget,
    /// The decoded request frame.
    pub frame: Vec<u8>,
    /// Budget for the whole call.
    pub timeout: Duration,
}

impl SendRequest {
    /// Check the target, the frame and the timeout (1..=30000 ms, default 15000).
    pub fn validate(self) -> Result<SendJob, ApiError> {
        let target = parse_target(&self.node_id, self.relay_url.as_deref(), self.addrs)?;
        let frame = decode_frame(&self.frame)?;
        let ms = self.timeout_ms.unwrap_or(DEFAULT_SEND_TIMEOUT_MS);
        if !(1..=MAX_SEND_TIMEOUT_MS).contains(&ms) {
            return Err(ApiError::bad("timeout_ms must be 1..=30000"));
        }
        Ok(SendJob {
            target,
            frame,
            timeout: Duration::from_millis(ms),
        })
    }
}

/// Reply of `POST /v1/send`.
#[derive(Serialize)]
pub struct SendReply {
    /// The peer's reply frame, base64.
    pub frame: String,
    /// `direct` or `relay`.
    pub path: &'static str,
    /// Negotiated key-exchange group name.
    pub kx: String,
}

/// Body of `POST /v1/inbox/next`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct InboxNextRequest {
    wait_ms: u64,
}

impl InboxNextRequest {
    /// The wait, at most 25000 ms.
    pub fn wait(&self) -> Result<Duration, ApiError> {
        if self.wait_ms > MAX_WAIT_MS {
            return Err(ApiError::bad("wait_ms must be 0..=25000"));
        }
        Ok(Duration::from_millis(self.wait_ms))
    }
}

/// Reply of `POST /v1/inbox/next` when a request is waiting.
#[derive(Serialize)]
pub struct InboxItemReply {
    /// Id to answer with `/v1/inbox/reply`.
    pub id: u64,
    /// TLS-authenticated id of the sender.
    pub node_id: String,
    /// The request frame, base64.
    pub frame: String,
    /// `direct` or `relay`.
    pub path: &'static str,
    /// `"pair"` for a request that came in on a rendezvous; absent for messages.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub via: Option<&'static str>,
    /// The rendezvous node id for a pair request; absent for messages.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub rendezvous: Option<String>,
}

/// Body of `POST /v1/inbox/reply`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct InboxReplyRequest {
    id: u64,
    frame: String,
}

impl InboxReplyRequest {
    /// The item id and the decoded reply frame.
    pub fn validate(self) -> Result<(u64, Vec<u8>), ApiError> {
        Ok((self.id, decode_frame(&self.frame)?))
    }
}

/// Body of `POST /v1/admit`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AdmitRequest {
    node_ids: Vec<String>,
    hello_open: bool,
}

/// Who may talk to us: admitted node ids, and whether anyone may fetch our hello.
pub struct AdmitSet {
    /// Node ids allowed to send requests.
    pub ids: HashSet<PublicKey>,
    /// True when any node may still get our hello.
    pub hello_open: bool,
}

/// The keys behind a list of node ids, or None when one isn't written as an id.
///
/// 64 hex characters that aren't a valid key are skipped, not refused: a room's
/// log accepts any 64 hex, nothing can ever connect as such an id, and refusing
/// the list would freeze everyone else in it.
pub(crate) fn parse_node_ids(texts: &[String]) -> Option<Vec<PublicKey>> {
    let mut nodes = Vec::with_capacity(texts.len());
    for text in texts {
        match text.parse::<PublicKey>() {
            Ok(node) => nodes.push(node),
            Err(_) if is_hex_id(text) => {}
            Err(_) => return None,
        }
    }
    Some(nodes)
}

fn is_hex_id(text: &str) -> bool {
    text.len() == 64 && text.bytes().all(|b| b.is_ascii_hexdigit())
}

impl AdmitRequest {
    /// Check the count and every node id.
    pub fn validate(self) -> Result<AdmitSet, ApiError> {
        if self.node_ids.len() > MAX_ADMITTED {
            return Err(ApiError::bad("at most 512 node_ids"));
        }
        let ids = parse_node_ids(&self.node_ids)
            .ok_or_else(|| ApiError::bad("node_ids must be node ids"))?;
        Ok(AdmitSet {
            ids: ids.into_iter().collect(),
            hello_open: self.hello_open,
        })
    }
}

/// One live message link in `GET /v1/links`.
#[derive(Serialize)]
pub struct LinkEntry {
    /// The peer's authenticated id.
    pub node_id: String,
    /// `direct` or `relay`.
    pub path: &'static str,
    /// Round-trip time of the selected path.
    pub rtt_ms: u64,
    /// `in` (they dialed) or `out` (we dialed).
    pub dir: &'static str,
    /// Seconds since the link last carried a request.
    pub idle_s: u64,
}

/// Reply of `GET /v1/links`.
#[derive(Serialize)]
pub struct LinksReply {
    /// All live links.
    pub links: Vec<LinkEntry>,
}
