//! One room's relay: iroh-relay's `RelayService` behind our own https accept
//! loop. No plain-http listener, no static pages, nothing but the relay path.

use std::collections::HashSet;
use std::net::{IpAddr, Ipv4Addr, SocketAddr};
use std::num::NonZeroU32;
use std::sync::Arc;
use std::time::Duration;

use iroh::{PublicKey, RelayUrl};
use iroh_relay::KeyCache;
use iroh_relay::http::ProtocolVersion;
use iroh_relay::server::http_server::TlsConfig;
use iroh_relay::server::{ClientRateLimit, Metrics, RelayService, RelayUrls};
use rustls::pki_types::{CertificateDer, PrivateKeyDer};
use tokio::net::TcpListener;
use tokio::task::JoinHandle;

use super::admit::RoomGate;
use crate::api_relay::{RelayEntry, RelayStarted};
use crate::api_types::ApiError;

/// A client must finish TLS and the HTTP upgrade within this long.
const ESTABLISH_TIMEOUT: Duration = Duration::from_secs(10);
/// Pause after a failed accept so a persistent error can't spin a core.
const ACCEPT_RETRY_DELAY: Duration = Duration::from_millis(100);
/// How long closing waits for the connected clients to be told.
const CLOSE_TIMEOUT: Duration = Duration::from_secs(2);
/// How often removed clients are looked for, and for how long. Longer than the
/// relay's 30 s write and handshake limits.
const EVICT_EVERY: Duration = Duration::from_millis(50);
const EVICT_FOR: Duration = Duration::from_secs(40);
/// Keys the relay remembers. Its default (1M, about 56 MB) is fillable by one member.
const KEY_CACHE_KEYS: usize = 1024;
/// What one room's relay reads per second, shared evenly between its members.
pub const ROOM_BYTES_PER_S: u32 = 2_000_000;
/// No member's share goes below this, however big the room.
pub const MIN_CLIENT_BYTES_PER_S: u32 = 200_000;

/// The receive rate of each client in a room of `members`.
fn client_rate(members: usize) -> NonZeroU32 {
    let members = u32::try_from(members.max(1)).unwrap_or(u32::MAX);
    let rate = (ROOM_BYTES_PER_S / members).max(MIN_CLIENT_BYTES_PER_S);
    // The floor is above zero.
    NonZeroU32::new(rate).unwrap_or(NonZeroU32::MIN)
}

/// A validated request to run one room's relay. No `Debug`: it holds a key.
pub struct RelayJob {
    pub room_id: String,
    pub bind: SocketAddr,
    /// The address members are told to dial.
    pub public_ip: IpAddr,
    /// The port they dial, when a router forwards another one than we bind.
    pub public_port: Option<u16>,
    pub cert_der: Vec<u8>,
    /// PKCS8.
    pub key_der: Vec<u8>,
    pub members: HashSet<PublicKey>,
}

/// A running room relay.
pub struct RoomRelay {
    gate: Arc<RoomGate>,
    service: RelayService,
    relay_url: String,
    local_url: String,
    accept_task: JoinHandle<()>,
}

impl RoomRelay {
    /// Bind the port and start serving; relayed bytes are counted in `metrics`.
    ///
    /// Errors: 400 for a cert or key that doesn't work, 502 when the port
    /// can't be opened. The words never carry an address or key material.
    pub async fn open(job: RelayJob, metrics: Arc<Metrics>) -> Result<RoomRelay, ApiError> {
        let tls = tls_config(job.cert_der, job.key_der)?;
        let listener = TcpListener::bind(job.bind).await.map_err(port_failed)?;
        let port = listener.local_addr().map_err(port_failed)?.port();
        let public = SocketAddr::new(job.public_ip, job.public_port.unwrap_or(port));
        let relay_url = format!("https://{public}");
        let local_url = format!("https://{}", SocketAddr::from((Ipv4Addr::LOCALHOST, port)));
        let rate = client_rate(job.members.len());
        let gate = Arc::new(RoomGate::new(job.members));
        let service = service(gate.clone(), [&relay_url, &local_url], rate, metrics)?;
        let accept_task = tokio::spawn(accept_loop(listener, service.clone(), tls));
        Ok(RoomRelay {
            gate,
            service,
            relay_url,
            local_url,
            accept_task,
        })
    }

    /// The reply of the start route.
    pub fn started(&self) -> RelayStarted {
        RelayStarted {
            relay_url: self.relay_url.clone(),
            local_url: self.local_url.clone(),
        }
    }

    /// This relay's row in the list route.
    pub fn entry(&self, room_id: &str) -> RelayEntry {
        RelayEntry {
            room_id: room_id.to_string(),
            relay_url: self.relay_url.clone(),
            members: self.gate.member_count(),
            clients: self.gate.clients().iter().map(|k| k.to_string()).collect(),
        }
    }

    /// Admit nobody, free the port and drop every client.
    pub async fn close(mut self) {
        self.gate.close();
        self.accept_task.abort();
        // Waiting makes sure the listener is gone before the port is reused.
        let _ = (&mut self.accept_task).await;
        // A timeout only means some clients get no goodbye; `evict` drops them.
        let _ = tokio::time::timeout(CLOSE_TIMEOUT, self.service.shutdown()).await;
        evict(&self.service, &self.gate);
    }
}

impl Drop for RoomRelay {
    fn drop(&mut self) {
        self.accept_task.abort();
    }
}

fn port_failed(error: std::io::Error) -> ApiError {
    ApiError::network(format!("couldn't open the relay port: {}", error.kind()))
}

fn tls_config(cert_der: Vec<u8>, key_der: Vec<u8>) -> Result<TlsConfig, ApiError> {
    // The rustls error text is never passed on.
    let unfit = || ApiError::bad("cert_der and key_der don't fit together");
    let key = PrivateKeyDer::try_from(key_der).map_err(|_| unfit())?;
    let config = rustls::ServerConfig::builder_with_provider(iroh_relay::tls::default_provider())
        .with_safe_default_protocol_versions()
        .map_err(|_| unfit())?
        .with_no_client_auth()
        .with_single_cert(vec![CertificateDer::from(cert_der)], key)
        .map_err(|_| unfit())?;
    Ok(TlsConfig::new(Arc::new(config)))
}

fn service(
    gate: Arc<RoomGate>,
    urls: [&str; 2],
    rate: NonZeroU32,
    metrics: Arc<Metrics>,
) -> Result<RelayService, ApiError> {
    let unusable = || ApiError::bad("public_ip doesn't form a relay url");
    let urls: Vec<RelayUrl> = urls
        .iter()
        .map(|url| url.parse().map_err(|_| unusable()))
        .collect::<Result<_, _>>()?;
    RelayService::builder()
        .access(gate)
        .client_rx_ratelimit(ClientRateLimit::new(rate))
        .metrics(metrics)
        .key_cache(KeyCache::new(KEY_CACHE_KEYS))
        .relay_urls(RelayUrls::new(urls).map_err(|_| unusable())?)
        // V3 binds a client's signature to our url, so no other relay can replay it.
        .min_protocol_version(ProtocolVersion::V3)
        .build()
        .map_err(|_| unusable())
}

async fn accept_loop(listener: TcpListener, service: RelayService, tls: TlsConfig) {
    loop {
        // The peer's address is dropped here and never looked at.
        let Ok((stream, _)) = listener.accept().await else {
            tokio::time::sleep(ACCEPT_RETRY_DELAY).await;
            continue;
        };
        tokio::spawn(service.clone().handle_connection(
            stream,
            Some(tls.clone()),
            ESTABLISH_TIMEOUT,
        ));
    }
}

/// Disconnect every client that isn't a member. It keeps looking because a
/// client that passed `on_connect` just before the change registers a moment
/// after it, so a single `disconnect` call can miss it.
pub(super) fn evict(service: &RelayService, gate: &Arc<RoomGate>) {
    let (service, gate) = (service.clone(), gate.clone());
    tokio::spawn(async move {
        let _ = tokio::time::timeout(EVICT_FOR, async {
            loop {
                let outsiders = gate.outsiders();
                if outsiders.is_empty() {
                    break;
                }
                for id in outsiders {
                    service.clients().disconnect(id, None);
                }
                tokio::time::sleep(EVICT_EVERY).await;
            }
        })
        .await;
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_room_shares_its_rate_down_to_a_floor() {
        for (members, rate) in [(1, 2_000_000), (4, 500_000), (200, 200_000)] {
            assert_eq!(client_rate(members).get(), rate, "{members} members");
        }
    }
}
