//! Builds the iroh endpoint from a validated `/v1/start` request.

use iroh::endpoint::{QuicTransportConfig, VarInt, presets};
use iroh::{Endpoint, RelayMap, RelayMode, SecretKey};

use super::dns;
use super::msg::MSG_ALPN;
use super::rendezvous::PAIR_ALPN;
use crate::api_types::{RelayChoice, StartConfig};
use crate::relay::{Pins, ca_tls};

/// ALPN of the hello swap, version 0. The message ALPN is `msg::MSG_ALPN`.
pub const HELLO_ALPN: &[u8] = b"signal/rooms/hello/0";

/// Most request streams a peer may open at once on one link. Set in the transport
/// config because QUIC stream credit already granted can't be taken back later.
const MAX_PEER_STREAMS: u32 = 8;

/// Which network the endpoint lives on.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum NetMode {
    /// Production: n0 address lookup plus the relay choice from the request.
    N0,
    /// Tests only: no relays, no discovery, bound to 127.0.0.1, so the suite
    /// runs hermetically on CI without internet. `main` never uses this.
    LoopbackOnly,
    /// Tests only: no relay map, no discovery and no IP paths, so the only way
    /// between two endpoints is a member relay given as a dial hint.
    RelayLoopback,
}

/// Relay mode for a request: public, custom only, or the union of both.
/// iroh keeps a relay set and picks the home relay by latency, so
/// "public then custom" can't be an ordering; it is the union.
fn relay_mode(cfg: &StartConfig) -> Result<RelayMode, String> {
    if cfg.relay_choice == RelayChoice::Public {
        return Ok(RelayMode::Default);
    }
    let texts: Vec<String> = cfg.relay_urls.iter().map(|u| u.to_string()).collect();
    let custom = RelayMap::try_from_iter(texts.iter().map(String::as_str))
        .map_err(|_| "custom relay urls don't form a relay map".to_string())?;
    if cfg.relay_choice == RelayChoice::Custom {
        return Ok(RelayMode::Custom(custom));
    }
    let both = RelayMode::Default.relay_map();
    both.extend(&custom);
    Ok(RelayMode::Custom(both))
}

/// Bind the endpoint with the request's key and relays, trusting `pins`.
///
/// Errors with a short message (never the key) when the relays are unusable
/// or the socket can't bind.
pub async fn bind_endpoint(
    cfg: &StartConfig,
    mode: NetMode,
    pins: &Pins,
) -> Result<Endpoint, String> {
    let alpns = vec![HELLO_ALPN.to_vec(), MSG_ALPN.to_vec()];
    bind_with(cfg, &cfg.secret_key, mode, alpns, Some(pins)).await
}

/// Bind a short-lived rendezvous endpoint with the caller's key, listening on
/// the pairing ALPN only. Same relays and limits as the main endpoint, but it
/// never trusts a member's cert pin.
pub async fn bind_rendezvous(
    cfg: &StartConfig,
    secret_key: &[u8; 32],
    mode: NetMode,
) -> Result<Endpoint, String> {
    bind_with(cfg, secret_key, mode, vec![PAIR_ALPN.to_vec()], None).await
}

async fn bind_with(
    cfg: &StartConfig,
    secret_key: &[u8; 32],
    mode: NetMode,
    alpns: Vec<Vec<u8>>,
    pins: Option<&Pins>,
) -> Result<Endpoint, String> {
    let builder = match mode {
        NetMode::N0 => Endpoint::builder(presets::N0)
            .relay_mode(relay_mode(cfg)?)
            .dns_resolver(dns::resolver()),
        NetMode::LoopbackOnly => Endpoint::builder(presets::Minimal)
            .relay_mode(RelayMode::Disabled)
            .clear_ip_transports()
            .bind_addr("127.0.0.1:0")
            .map_err(|_| "loopback bind address rejected".to_string())?,
        NetMode::RelayLoopback => Endpoint::builder(presets::Minimal)
            .relay_mode(RelayMode::Custom(RelayMap::empty()))
            .clear_ip_transports(),
    };
    let mut builder = builder
        .transport_config(
            QuicTransportConfig::builder()
                .max_concurrent_bidi_streams(VarInt::from_u32(MAX_PEER_STREAMS))
                .build(),
        )
        .secret_key(SecretKey::from_bytes(secret_key))
        .alpns(alpns);
    if cfg.relay_only {
        builder = builder.clear_ip_transports();
    }
    if let Some(pins) = pins {
        builder = builder.ca_tls_config(ca_tls(pins));
    }
    builder
        .bind()
        .await
        .map_err(|e| format!("endpoint bind failed: {e}"))
}
