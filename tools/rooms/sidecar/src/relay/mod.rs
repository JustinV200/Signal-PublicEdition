//! The member relay (M4): one iroh relay per room, run on a member's PC, plus
//! the client side that pins its cert and keeps links through it.
//!
//! Peer addresses: `iroh-relay` puts them in `tracing` spans. The sidecar has
//! no tracing subscriber, so they go nowhere. Never add one, never call
//! `tracing_subscriber`, and never print a `SocketAddr` or an iroh error's
//! `Debug` from this module.

mod admit;
mod keeper;
mod pins;
mod server;

use std::collections::BTreeMap;
use std::sync::Arc;

use iroh_relay::server::Metrics;
use tokio::sync::Mutex;

pub use keeper::{RelayRoute, Routes, keep_loop};
pub use pins::{Pins, ca_tls};
pub use server::{RelayJob, RoomRelay};

use crate::api_relay::{RelayEntry, RelayStarted};
use crate::api_types::ApiError;

/// Most rooms one sidecar relays at once.
pub const MAX_ROOM_RELAYS: usize = 4;

/// The running room relays, by room id.
#[derive(Default)]
pub struct RelayHub {
    rooms: Mutex<BTreeMap<String, RoomRelay>>,
    /// One count for every relay, so it survives relay restarts.
    metrics: Arc<Metrics>,
}

impl RelayHub {
    /// Run `job`'s room relay. A relay already running for the room is closed
    /// first, so the new member set and cert replace the old ones.
    ///
    /// Errors: 409 for a fifth room, else what `RoomRelay::open` returns.
    pub async fn start(&self, job: RelayJob) -> Result<RelayStarted, ApiError> {
        let mut rooms = self.rooms.lock().await;
        if let Some(old) = rooms.remove(&job.room_id) {
            old.close().await;
        }
        if rooms.len() >= MAX_ROOM_RELAYS {
            return Err(ApiError::conflict("at most 4 rooms relayed"));
        }
        let room_id = job.room_id.clone();
        let relay = RoomRelay::open(job, self.metrics.clone()).await?;
        let started = relay.started();
        rooms.insert(room_id, relay);
        Ok(started)
    }

    /// Stop the room's relay; false when it wasn't running.
    pub async fn stop(&self, room_id: &str) -> bool {
        let Some(relay) = self.rooms.lock().await.remove(room_id) else {
            return false;
        };
        relay.close().await;
        true
    }

    /// Every running relay, by room id.
    pub async fn list(&self) -> Vec<RelayEntry> {
        let rooms = self.rooms.lock().await;
        rooms.iter().map(|(id, relay)| relay.entry(id)).collect()
    }

    /// Bytes relayed in plus out by every relay since this sidecar started.
    pub fn used_bytes(&self) -> u64 {
        self.metrics.bytes_recv.get() + self.metrics.bytes_sent.get()
    }

    /// Stop every relay.
    pub async fn close_all(&self) {
        let rooms = std::mem::take(&mut *self.rooms.lock().await);
        for relay in rooms.into_values() {
            relay.close().await;
        }
    }
}
