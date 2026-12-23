//! Request and reply shapes of the member relay routes (`/v1/member_relay/*`)
//! plus their validation. Errors never echo a cert, a key or an address.

use std::collections::HashSet;
use std::net::{IpAddr, SocketAddr};

use data_encoding::BASE64;
use iroh::{PublicKey, RelayUrl};
use serde::{Deserialize, Serialize};

use crate::api_msg::parse_node_ids;
use crate::api_types::{ApiError, parse_relay_url, parse_seed};
use crate::relay::{RelayJob, RelayRoute};

const MAX_DER_BYTES: usize = 1536;
const MAX_MEMBERS: usize = 256;
const MAX_ROUTES: usize = 8;
const MAX_ROUTE_PEERS: usize = 64;

/// Body of `POST /v1/member_relay/start`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RelayStartRequest {
    room_id: String,
    bind: String,
    public_ip: String,
    public_port: Option<u16>,
    cert_der: String,
    key_der: String,
    members: Vec<String>,
}

impl RelayStartRequest {
    /// Check every field and turn it into a job.
    pub fn validate(self) -> Result<RelayJob, ApiError> {
        parse_seed(&self.room_id, "room_id")?;
        let bind: SocketAddr = self
            .bind
            .parse()
            .map_err(|_| ApiError::bad("bind must be ip:port"))?;
        if !(bind.ip().is_unspecified() || bind.ip().is_loopback()) {
            return Err(ApiError::bad("bind must be 0.0.0.0, [::] or loopback"));
        }
        if bind.port() == 0 && !bind.ip().is_loopback() {
            return Err(ApiError::bad("port 0 is only for loopback"));
        }
        let public_ip: IpAddr = self
            .public_ip
            .parse()
            .map_err(|_| ApiError::bad("public_ip must be an ip address"))?;
        if public_ip.is_unspecified() || public_ip.is_multicast() {
            return Err(ApiError::bad("public_ip can't be unspecified or multicast"));
        }
        if self.public_port == Some(0) {
            return Err(ApiError::bad("public_port must be 1..=65535"));
        }
        let members = parse_nodes(&self.members, "members")?;
        // Counted after skipping; none left is a relay that admits nobody.
        if members.len() > MAX_MEMBERS {
            return Err(ApiError::bad("at most 256 members"));
        }
        Ok(RelayJob {
            room_id: self.room_id,
            bind,
            public_ip,
            public_port: self.public_port,
            cert_der: parse_der(&self.cert_der, "cert_der")?,
            key_der: parse_der(&self.key_der, "key_der")?,
            members: members.into_iter().collect(),
        })
    }
}

/// Body of `POST /v1/member_relay/stop`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RelayStopRequest {
    room_id: String,
}

impl RelayStopRequest {
    /// The room to stop relaying.
    pub fn validate(self) -> Result<String, ApiError> {
        parse_seed(&self.room_id, "room_id")?;
        Ok(self.room_id)
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RouteWire {
    relay_url: String,
    cert_der: String,
    peers: Vec<String>,
}

/// Body of `POST /v1/member_relay/routes`.
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct RoutesRequest {
    routes: Vec<RouteWire>,
}

impl RoutesRequest {
    /// Check every route. A bad one is left out, so it can't take the others
    /// (which may be other rooms') down with it.
    pub fn validate(self) -> Result<Vec<RelayRoute>, ApiError> {
        if self.routes.len() > MAX_ROUTES {
            return Err(ApiError::bad("at most 8 routes"));
        }
        Ok(self
            .routes
            .into_iter()
            .filter_map(|r| parse_route(r).ok())
            .collect())
    }
}

fn parse_route(wire: RouteWire) -> Result<RelayRoute, ApiError> {
    let (relay_url, ip) = parse_member_url(&wire.relay_url)?;
    let peers = parse_nodes(&wire.peers, "peers")?;
    if wire.peers.len() > MAX_ROUTE_PEERS {
        return Err(ApiError::bad("at most 64 peers per route"));
    }
    Ok(RelayRoute {
        relay_url,
        ip,
        cert_der: parse_der(&wire.cert_der, "cert_der")?,
        peers,
    })
}

/// A member relay url is `https://<ip>:<port>` and nothing else.
fn parse_member_url(text: &str) -> Result<(RelayUrl, IpAddr), ApiError> {
    let url = parse_relay_url(text)?;
    let host = url.host_str().unwrap_or_default();
    let ip: IpAddr = host
        .trim_start_matches('[')
        .trim_end_matches(']')
        .parse()
        .map_err(|_| ApiError::bad("a member relay url must use an ip address"))?;
    // Comparing with the one canonical spelling rules out a missing port, a
    // path, a query and user info at once.
    let port = url.port_or_known_default().unwrap_or_default();
    let canonical = format!("https://{}", SocketAddr::new(ip, port));
    if text.strip_suffix('/').unwrap_or(text) != canonical {
        return Err(ApiError::bad(
            "a member relay url must be https://<ip>:<port>",
        ));
    }
    Ok((url, ip))
}

/// Unique node ids; ids that aren't keys are skipped (see `parse_node_ids`).
fn parse_nodes(texts: &[String], field: &str) -> Result<Vec<PublicKey>, ApiError> {
    let nodes =
        parse_node_ids(texts).ok_or_else(|| ApiError::bad(format!("{field} must be node ids")))?;
    let mut seen = HashSet::new();
    if !nodes.iter().all(|node| seen.insert(*node)) {
        return Err(ApiError::bad(format!("{field} must be unique")));
    }
    Ok(nodes)
}

fn parse_der(text: &str, field: &str) -> Result<Vec<u8>, ApiError> {
    BASE64
        .decode(text.as_bytes())
        .ok()
        .filter(|der| (1..=MAX_DER_BYTES).contains(&der.len()))
        .ok_or_else(|| ApiError::bad(format!("{field} must be base64 of 1..=1536 bytes")))
}

/// Reply of the start route.
#[derive(Serialize)]
pub struct RelayStarted {
    /// What members dial.
    pub relay_url: String,
    /// What this PC dials.
    pub local_url: String,
}

/// One running relay.
#[derive(Serialize)]
pub struct RelayEntry {
    pub room_id: String,
    pub relay_url: String,
    /// How many node ids are admitted.
    pub members: usize,
    /// The connected node ids.
    pub clients: Vec<String>,
}
