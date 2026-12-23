//! The table of live message links, one entry per QUIC connection. A link is
//! reused for every request to that node and closed after 60 s without one.

use std::collections::HashMap;
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::{Duration, Instant};

use iroh::PublicKey;
use iroh::endpoint::Connection;

use super::CODE_IDLE;
use crate::api_msg::LinkEntry;
use crate::net::link_info::selected_path_and_rtt;

/// A link with no request for this long is closed.
pub const LINK_IDLE: Duration = Duration::from_secs(60);
/// Most links at once.
pub const MAX_LINKS: usize = 128;
/// How often the sweeper looks for idle links.
const SWEEP_EVERY: Duration = Duration::from_secs(10);

struct Link {
    conn: Connection,
    dir: &'static str,
    last_used: Instant,
}

/// Live links keyed by QUIC `stable_id`, so two links to one node (both sides
/// dialed at once) coexist; each is served, swept and listed.
#[derive(Default)]
pub struct Conns(Mutex<HashMap<usize, Link>>);

impl Conns {
    fn lock(&self) -> MutexGuard<'_, HashMap<usize, Link>> {
        // Plain inserts and removes; a poisoned lock is still a valid map.
        self.0.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// The most recently used live link to `node`, touched. Dead links are dropped.
    pub fn get(&self, node: &PublicKey) -> Option<Connection> {
        let mut links = self.lock();
        links.retain(|_, link| link.conn.close_reason().is_none());
        let best = links
            .values_mut()
            .filter(|link| link.conn.remote_id() == *node)
            .max_by_key(|link| link.last_used)?;
        best.last_used = Instant::now();
        Some(best.conn.clone())
    }

    /// Whether a live link to `node` exists. Doesn't count as using it.
    pub fn has_live(&self, node: &PublicKey) -> bool {
        self.lock()
            .values()
            .any(|l| l.conn.remote_id() == *node && l.conn.close_reason().is_none())
    }

    /// Track a link; false when the table is full (the caller closes it).
    pub fn insert(&self, conn: Connection, dir: &'static str) -> bool {
        let mut links = self.lock();
        if links.len() >= MAX_LINKS {
            return false;
        }
        let link = Link {
            dir,
            last_used: Instant::now(),
            conn: conn.clone(),
        };
        links.insert(conn.stable_id(), link);
        true
    }

    /// Mark a link as just used.
    pub fn touch(&self, stable_id: usize) {
        if let Some(link) = self.lock().get_mut(&stable_id) {
            link.last_used = Instant::now();
        }
    }

    /// Forget a link (it closed).
    pub fn remove(&self, stable_id: usize) {
        self.lock().remove(&stable_id);
    }

    /// Close and remove every link idle for at least `max_idle`; returns how many.
    pub fn close_idle(&self, max_idle: Duration) -> usize {
        let mut links = self.lock();
        let before = links.len();
        links.retain(|_, link| {
            let keep = link.last_used.elapsed() < max_idle;
            if !keep {
                link.conn.close(CODE_IDLE.into(), b"idle");
            }
            keep
        });
        before - links.len()
    }

    /// Every live link, for `GET /v1/links`.
    pub fn list(&self) -> Vec<LinkEntry> {
        let links = self.lock();
        links
            .values()
            .filter(|link| link.conn.close_reason().is_none())
            .map(|link| {
                let (path, rtt_ms) = selected_path_and_rtt(&link.conn).unwrap_or(("relay", 0));
                LinkEntry {
                    node_id: link.conn.remote_id().to_string(),
                    path,
                    rtt_ms,
                    dir: link.dir,
                    idle_s: link.last_used.elapsed().as_secs(),
                }
            })
            .collect()
    }
}

/// Close idle links every 10 s until the task is aborted.
pub async fn sweep_loop(conns: Arc<Conns>) {
    loop {
        tokio::time::sleep(SWEEP_EVERY).await;
        conns.close_idle(LINK_IDLE);
    }
}
