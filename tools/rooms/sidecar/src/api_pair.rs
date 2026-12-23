//! Request and reply shapes of the rendezvous routes (`/v1/rendezvous/*`) plus
//! their validation. Frames stay opaque base64, as in `api_msg`; the dial
//! route reuses `api_msg::SendRequest`.

use std::time::Duration;

use iroh::PublicKey;
use serde::{Deserialize, Serialize};

use crate::api_msg::SendJob;
use crate::api_types::{ApiError, parse_seed};

/// Largest pair frame: requests into a rendezvous and `/v1/rendezvous/dial`
/// frames. Its base64 fits the 64 KiB control body cap.
pub const MAX_PAIR_FRAME_BYTES: usize = 32 * 1024;
/// Longest rendezvous lifetime, one day.
pub const MAX_TTL_S: u64 = 86_400;

/// Body of `POST /v1/rendezvous/open`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OpenRequest {
    secret_key: String,
    ttl_s: u64,
}

/// A validated open. Deliberately has no `Debug` (it holds a secret key).
pub struct OpenJob {
    /// The rendezvous endpoint's 32-byte Ed25519 seed.
    pub secret_key: [u8; 32],
    /// How long the endpoint stays open.
    pub ttl: Duration,
}

impl OpenRequest {
    /// Check the key (64 lowercase hex) and the ttl (1..=86400 s).
    pub fn validate(self) -> Result<OpenJob, ApiError> {
        let secret_key = parse_seed(&self.secret_key, "secret_key")?;
        if !(1..=MAX_TTL_S).contains(&self.ttl_s) {
            return Err(ApiError::bad("ttl_s must be 1..=86400"));
        }
        Ok(OpenJob {
            secret_key,
            ttl: Duration::from_secs(self.ttl_s),
        })
    }
}

/// Reply of `POST /v1/rendezvous/open`.
#[derive(Serialize)]
pub struct OpenReply {
    /// The rendezvous node id (lowercase hex).
    pub node_id: String,
    /// Its direct addresses, for dialers that can't look it up.
    pub direct_addrs: Vec<String>,
}

/// Body of `POST /v1/rendezvous/close`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CloseRequest {
    node_id: String,
}

impl CloseRequest {
    /// The rendezvous node id to close.
    pub fn validate(self) -> Result<PublicKey, ApiError> {
        self.node_id
            .parse()
            .map_err(|_| ApiError::bad("node_id doesn't parse"))
    }
}

/// Refuse a dial frame over `MAX_PAIR_FRAME_BYTES`.
pub fn check_pair_frame(job: &SendJob) -> Result<(), ApiError> {
    if job.frame.len() > MAX_PAIR_FRAME_BYTES {
        return Err(ApiError::bad("pair frame must be at most 32768 bytes"));
    }
    Ok(())
}
