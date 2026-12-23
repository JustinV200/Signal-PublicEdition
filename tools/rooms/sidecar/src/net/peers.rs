//! Bounded record of peers that greeted us, keyed by node id.

use std::collections::HashMap;

use iroh::endpoint::WeakConnectionHandle;

use super::link_info::selected_path_kind;
use crate::api_types::PeerEntry;

/// Most peers remembered; the oldest `seen_at` is evicted first.
pub const MAX_SEEN_PEERS: usize = 256;

/// A seen peer plus a weak handle to its connection. The handle doesn't keep
/// the connection alive; it only lets `newest_first` read the live path.
struct Seen {
    entry: PeerEntry,
    conn: WeakConnectionHandle,
}

/// Seen peers, one entry per node id (a re-greeting replaces its entry).
#[derive(Default)]
pub struct SeenPeers {
    entries: HashMap<String, Seen>,
}

impl SeenPeers {
    /// Record a greeting, evicting the oldest entry when full.
    pub fn record(&mut self, entry: PeerEntry, conn: WeakConnectionHandle) {
        if !self.entries.contains_key(&entry.node_id) && self.entries.len() >= MAX_SEEN_PEERS {
            let oldest = self
                .entries
                .values()
                .min_by_key(|s| s.entry.seen_at)
                .map(|s| s.entry.node_id.clone());
            if let Some(id) = oldest {
                self.entries.remove(&id);
            }
        }
        self.entries
            .insert(entry.node_id.clone(), Seen { entry, conn });
    }

    /// All entries, newest first. While a peer's connection is still open its
    /// `path` is the live selected path (hole punching can upgrade it after the
    /// greeting); once it's gone the value recorded at greeting time stays.
    pub fn newest_first(&self) -> Vec<PeerEntry> {
        let mut list: Vec<PeerEntry> = self
            .entries
            .values()
            .map(|seen| {
                let mut entry = seen.entry.clone();
                let live = seen.conn.upgrade().as_ref().and_then(selected_path_kind);
                if let Some(path) = live {
                    entry.path = path;
                }
                entry
            })
            .collect();
        list.sort_by_key(|e| std::cmp::Reverse(e.seen_at));
        list
    }
}
