//! Rendezvous endpoints for join-code pairing: up to 16 short-lived second
//! endpoints on ALPN `signal/rooms/pair/0`, each bound with a key the caller
//! gives. Strangers who know the code reach one with no admission; their
//! request frames land in the same inbox tagged `via: "pair"`. The sidecar
//! never parses a frame; the handshake itself is Python's.

pub mod dial;
pub mod serve;

use std::collections::HashMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use iroh::{Endpoint, PublicKey, SecretKey};
use tokio::sync::Mutex;
use tokio::task::JoinHandle;

use super::endpoint::{NetMode, bind_rendezvous};
use super::msg::inbox::Inbox;
use crate::api_pair::{OpenJob, OpenReply};
use crate::api_types::{ApiError, StartConfig};

/// ALPN of the pairing transport, version 0.
pub const PAIR_ALPN: &[u8] = b"signal/rooms/pair/0";
/// Most rendezvous endpoints open at once.
pub const MAX_OPEN: usize = 16;
/// How long closing one endpoint may take.
const CLOSE_TIMEOUT: Duration = Duration::from_secs(2);

/// What a rendezvous needs from the running sidecar.
pub struct PairEnv {
    /// Relay choice and limits, taken from `/v1/start`.
    pub cfg: Arc<StartConfig>,
    /// Real network or loopback test mode.
    pub mode: NetMode,
    /// The inbox pair requests are queued into.
    pub inbox: Arc<Inbox>,
}

struct Slot {
    /// Which open this is, so an old timer can't close a reopened key.
    generation: u64,
    endpoint: Endpoint,
    accept_task: JoinHandle<()>,
}

/// The open rendezvous endpoints.
#[derive(Default)]
pub struct Rendezvous {
    open: Mutex<HashMap<PublicKey, Slot>>,
    next_generation: AtomicU64,
}

impl Rendezvous {
    /// Bind a rendezvous endpoint for `job.ttl`. The lock is held across the
    /// bind so the count and duplicate checks can't race (opens are rare).
    /// 409 when the key is already open or 16 are open, 502 on bind failure.
    pub async fn open(self: &Arc<Self>, env: PairEnv, job: OpenJob) -> Result<OpenReply, ApiError> {
        let mut open = self.open.lock().await;
        let id = SecretKey::from_bytes(&job.secret_key).public();
        if open.contains_key(&id) {
            return Err(ApiError::conflict("rendezvous already open"));
        }
        if open.len() >= MAX_OPEN {
            return Err(ApiError::conflict("at most 16 rendezvous open"));
        }
        let endpoint = bind_rendezvous(&env.cfg, &job.secret_key, env.mode)
            .await
            .map_err(ApiError::network)?;
        let reply = OpenReply {
            node_id: id.to_string(),
            direct_addrs: endpoint.addr().ip_addrs().map(|a| a.to_string()).collect(),
        };
        let accept_task = tokio::spawn(serve::accept_loop(endpoint.clone(), id, env.inbox));
        let generation = self.next_generation.fetch_add(1, Ordering::Relaxed);
        let slot = Slot {
            generation,
            endpoint,
            accept_task,
        };
        open.insert(id, slot);
        tokio::spawn(self.clone().expire(id, generation, job.ttl));
        Ok(reply)
    }

    /// After `ttl`, close the endpoint if it is still the same open.
    async fn expire(self: Arc<Self>, id: PublicKey, generation: u64, ttl: Duration) {
        tokio::time::sleep(ttl).await;
        let mut open = self.open.lock().await;
        if open
            .get(&id)
            .is_some_and(|slot| slot.generation == generation)
        {
            let slot = open.remove(&id);
            drop(open);
            if let Some(slot) = slot {
                shut(slot).await;
            }
        }
    }

    /// Close one rendezvous; false when it wasn't open.
    pub async fn close(&self, id: &PublicKey) -> bool {
        let slot = self.open.lock().await.remove(id);
        match slot {
            Some(slot) => {
                shut(slot).await;
                true
            }
            None => false,
        }
    }

    /// Close every rendezvous (shutdown).
    pub async fn close_all(&self) {
        let slots: Vec<Slot> = self.open.lock().await.drain().map(|(_, s)| s).collect();
        for slot in slots {
            shut(slot).await;
        }
    }
}

/// Stop accepting and close the endpoint (at most 2 s), outside the lock.
async fn shut(slot: Slot) {
    slot.accept_task.abort();
    // A timeout just means we drop it without the graceful close.
    let _ = tokio::time::timeout(CLOSE_TIMEOUT, slot.endpoint.close()).await;
}
