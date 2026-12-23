//! Request and reply shapes of the control API, plus their validation.
//! Every request struct rejects unknown fields; `validate()` turns the raw
//! wire form into checked values the rest of the sidecar can trust.

use std::net::SocketAddr;

use data_encoding::{BASE64, HEXLOWER};
use iroh::{EndpointAddr, PublicKey, RelayUrl};
use serde::{Deserialize, Serialize};

/// Largest accepted hello blob in either direction.
pub const MAX_HELLO_BYTES: usize = 16384;
/// Most relay URLs one `/v1/start` may carry.
const MAX_RELAY_URLS: usize = 8;
/// Longest accepted relay URL.
const MAX_URL_CHARS: usize = 256;
/// Most direct addresses one `/v1/hello` may carry.
const MAX_ADDRS: usize = 16;

/// A failed validation or state conflict, mapped to an HTTP status by the router.
#[derive(Debug)]
pub struct ApiError {
    /// HTTP status: 400 validation, 409 conflict, 502 network.
    pub status: u16,
    /// Plain-words reason; never contains the key or the hello.
    pub message: String,
}

impl ApiError {
    /// A 400 validation error.
    pub fn bad(message: impl Into<String>) -> ApiError {
        ApiError {
            status: 400,
            message: message.into(),
        }
    }
    /// A 409 state conflict.
    pub fn conflict(message: impl Into<String>) -> ApiError {
        ApiError {
            status: 409,
            message: message.into(),
        }
    }
    /// A 502 network failure.
    pub fn network(message: impl Into<String>) -> ApiError {
        ApiError {
            status: 502,
            message: message.into(),
        }
    }
}

/// Wire form of the relay choice inside `/v1/start`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RelaysWire {
    mode: String,
    urls: Vec<String>,
}

/// Body of `POST /v1/start`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct StartRequest {
    endpoint_secret_key: String,
    relays: RelaysWire,
    relay_only: bool,
    hello: String,
}

/// Which relays the endpoint may use.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum RelayChoice {
    /// n0's public relays.
    Public,
    /// Only the given URLs.
    Custom,
    /// Public relays plus the given URLs (a union; iroh picks by latency).
    PublicThenCustom,
}

/// A validated `/v1/start`. Deliberately has no `Debug` (it holds the secret key).
pub struct StartConfig {
    /// The 32-byte Ed25519 seed.
    pub secret_key: [u8; 32],
    /// Relay selection.
    pub relay_choice: RelayChoice,
    /// Custom relay URLs (empty for `Public`).
    pub relay_urls: Vec<RelayUrl>,
    /// Diagnostic: no direct paths.
    pub relay_only: bool,
    /// Our signed hello, opaque to the sidecar.
    pub hello: Vec<u8>,
}

pub(crate) fn parse_relay_url(text: &str) -> Result<RelayUrl, ApiError> {
    if text.len() > MAX_URL_CHARS || !text.starts_with("https://") {
        return Err(ApiError::bad(
            "relay url must be https and at most 256 chars",
        ));
    }
    text.parse()
        .map_err(|_| ApiError::bad("relay url doesn't parse"))
}

/// Decode 64 lowercase hex chars into 32 bytes (uppercase or junk is rejected).
/// `field` names the field in the error words.
pub(crate) fn parse_seed(text: &str, field: &'static str) -> Result<[u8; 32], ApiError> {
    let words = format!("{field} must be 64 lowercase hex chars");
    let bytes = HEXLOWER
        .decode(text.as_bytes())
        .map_err(|_| ApiError::bad(words.clone()))?;
    bytes.try_into().map_err(|_| ApiError::bad(words))
}

impl StartRequest {
    /// Check every field; errors say which rule failed but never echo values.
    pub fn validate(self) -> Result<StartConfig, ApiError> {
        let secret_key = parse_seed(&self.endpoint_secret_key, "endpoint_secret_key")?;
        let (relay_choice, wants_urls) = match self.relays.mode.as_str() {
            "public" => (RelayChoice::Public, false),
            "custom" => (RelayChoice::Custom, true),
            "public_then_custom" => (RelayChoice::PublicThenCustom, true),
            _ => return Err(ApiError::bad("unknown relays.mode")),
        };
        let urls = &self.relays.urls;
        let count_ok = if wants_urls {
            (1..=MAX_RELAY_URLS).contains(&urls.len())
        } else {
            urls.is_empty()
        };
        if !count_ok {
            return Err(ApiError::bad("relays.urls count doesn't fit relays.mode"));
        }
        let relay_urls = urls
            .iter()
            .map(|u| parse_relay_url(u))
            .collect::<Result<_, _>>()?;
        let hello = BASE64
            .decode(self.hello.as_bytes())
            .map_err(|_| ApiError::bad("hello isn't valid base64"))?;
        if hello.is_empty() || hello.len() > MAX_HELLO_BYTES {
            return Err(ApiError::bad("hello must be 1..=16384 bytes"));
        }
        Ok(StartConfig {
            secret_key,
            relay_choice,
            relay_urls,
            relay_only: self.relay_only,
            hello,
        })
    }
}

/// Body of `POST /v1/hello`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct HelloRequest {
    node_id: String,
    relay_url: Option<String>,
    addrs: Option<Vec<String>>,
}

/// A validated peer to dial (hello or message send).
pub struct PeerTarget {
    /// Peer to dial.
    pub node_id: PublicKey,
    /// Optional relay hint.
    pub relay_url: Option<RelayUrl>,
    /// Optional direct address hints.
    pub addrs: Vec<SocketAddr>,
}

impl PeerTarget {
    /// The iroh address to dial: the node id plus any hints.
    pub fn to_addr(&self) -> EndpointAddr {
        let mut addr = EndpointAddr::new(self.node_id);
        if let Some(url) = &self.relay_url {
            addr = addr.with_relay_url(url.clone());
        }
        for ip in &self.addrs {
            addr = addr.with_ip_addr(*ip);
        }
        addr
    }
}

/// Check a node id, relay url and addresses (shared by `/v1/hello` and `/v1/send`).
pub fn parse_target(
    node_id: &str,
    relay_url: Option<&str>,
    addrs: Option<Vec<String>>,
) -> Result<PeerTarget, ApiError> {
    let node_id = node_id
        .parse::<PublicKey>()
        .map_err(|_| ApiError::bad("node_id doesn't parse"))?;
    let relay_url = relay_url.map(parse_relay_url).transpose()?;
    let texts = addrs.unwrap_or_default();
    if texts.len() > MAX_ADDRS {
        return Err(ApiError::bad("at most 16 addrs"));
    }
    let addrs = texts
        .iter()
        .map(|a| a.parse::<SocketAddr>())
        .collect::<Result<_, _>>()
        .map_err(|_| ApiError::bad("addr must be ip:port"))?;
    Ok(PeerTarget {
        node_id,
        relay_url,
        addrs,
    })
}

impl HelloRequest {
    /// Check the node id, relay url and addresses.
    pub fn validate(self) -> Result<PeerTarget, ApiError> {
        parse_target(&self.node_id, self.relay_url.as_deref(), self.addrs)
    }
}

/// Reply of `GET /v1/status`.
#[derive(Serialize, Default)]
pub struct StatusReply {
    /// Whether `/v1/start` has run.
    pub started: bool,
    /// Our node id once started.
    pub node_id: Option<String>,
    /// First home relay URL, if any.
    pub home_relay: Option<String>,
    /// Our direct addresses.
    pub direct_addrs: Vec<String>,
    /// Whether direct paths are disabled.
    pub relay_only: bool,
}

/// Reply of `POST /v1/hello`.
#[derive(Serialize)]
pub struct HelloReply {
    /// TLS-authenticated id of the peer.
    pub remote_node_id: String,
    /// Peer's hello, base64.
    pub hello: String,
    /// Round-trip time of the selected path.
    pub rtt_ms: u64,
    /// `direct` or `relay`.
    pub path: &'static str,
    /// Negotiated key-exchange group name.
    pub kx: String,
}

/// One entry of `GET /v1/peers`.
#[derive(Serialize, Clone)]
pub struct PeerEntry {
    /// Authenticated id of the dialer.
    pub node_id: String,
    /// Its hello, base64.
    pub hello: String,
    /// Unix seconds when it greeted us.
    pub seen_at: u64,
    /// `direct` or `relay`.
    pub path: &'static str,
    /// Negotiated key-exchange group name.
    pub kx: String,
}

/// Reply of `GET /v1/peers`.
#[derive(Serialize)]
pub struct PeersReply {
    /// Newest first.
    pub peers: Vec<PeerEntry>,
}
