//! Who a room relay lets in: the current members' node ids (each a limited
//! number of new connections a minute), and which of them are connected. Fails
//! closed: after `close` nobody gets in.

use std::collections::{HashMap, HashSet, VecDeque};
use std::sync::{Mutex, MutexGuard};
use std::time::{Duration, Instant};

use iroh::PublicKey;
use iroh_relay::server::{Access, AccessControl, ClientRequest, ConnectionId};

/// Most new connections one member node gets within `WINDOW`.
const NEW_PER_WINDOW: usize = 10;
const WINDOW: Duration = Duration::from_secs(60);

/// One room's admission gate.
#[derive(Debug, Default)]
pub struct RoomGate {
    // One lock for both, so a removal can't slip between "allowed" and "recorded".
    inner: Mutex<GateState>,
}

#[derive(Debug, Default)]
struct GateState {
    members: HashSet<PublicKey>,
    live: HashMap<ConnectionId, PublicKey>,
    /// When each member's admitted connections of the last minute began.
    recent: HashMap<PublicKey, VecDeque<Instant>>,
}

impl RoomGate {
    /// A gate that admits exactly `members`.
    pub fn new(members: HashSet<PublicKey>) -> RoomGate {
        RoomGate {
            inner: Mutex::new(GateState {
                members,
                live: HashMap::new(),
                recent: HashMap::new(),
            }),
        }
    }

    fn lock(&self) -> MutexGuard<'_, GateState> {
        // Plain inserts and removes; a poisoned lock is still a valid state.
        self.inner.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Admit nobody from now on.
    pub fn close(&self) {
        self.lock().members.clear();
    }

    /// How many node ids are admitted.
    pub fn member_count(&self) -> usize {
        self.lock().members.len()
    }

    /// Connected nodes that aren't members now.
    pub fn outsiders(&self) -> HashSet<PublicKey> {
        let state = self.lock();
        state
            .live
            .values()
            .filter(|id| !state.members.contains(*id))
            .copied()
            .collect()
    }

    /// The distinct connected nodes, sorted.
    pub fn clients(&self) -> Vec<PublicKey> {
        let mut ids: Vec<PublicKey> = self.lock().live.values().copied().collect();
        ids.sort_by_key(|id| *id.as_bytes());
        ids.dedup();
        ids
    }

    /// Record the connection if the node is a member within its rate; false to
    /// refuse it. A refusal evicts nobody and doesn't count against the rate.
    fn enter(&self, connection: ConnectionId, node: PublicKey, now: Instant) -> bool {
        let mut state = self.lock();
        // Membership first, so outsiders never get an entry in `recent`.
        if !state.members.contains(&node) {
            return false;
        }
        let times = state.recent.entry(node).or_default();
        while times
            .front()
            .is_some_and(|t| now.duration_since(*t) >= WINDOW)
        {
            times.pop_front();
        }
        if times.len() >= NEW_PER_WINDOW {
            return false;
        }
        times.push_back(now);
        state.live.insert(connection, node);
        true
    }
}

impl AccessControl for RoomGate {
    // Reads only the two ids, which the relay handshake has proven; never the
    // request's headers or uri.
    async fn on_connect(&self, request: &ClientRequest) -> Access {
        if self.enter(
            request.connection_id(),
            request.endpoint_id(),
            Instant::now(),
        ) {
            Access::Allow
        } else {
            Access::Deny {
                reason: Some("not a current member of this room, or connecting too often".into()),
            }
        }
    }

    fn on_disconnect(&self, _endpoint_id: PublicKey, connection_id: ConnectionId) {
        self.lock().live.remove(&connection_id);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use iroh_relay::http::ProtocolVersion;

    fn request(node: PublicKey) -> ClientRequest {
        let parts = http::Request::new(()).into_parts().0;
        ClientRequest::new(node, ProtocolVersion::V3, parts)
    }

    #[tokio::test]
    async fn closing_turns_connected_members_into_outsiders_and_shuts_the_door() {
        let [member, stranger] = [1, 2].map(|n| iroh::SecretKey::from_bytes(&[n; 32]).public());
        let gate = RoomGate::new(HashSet::from([member]));
        let connected = request(member);
        assert_eq!(gate.on_connect(&connected).await, Access::Allow);
        assert_ne!(gate.on_connect(&request(stranger)).await, Access::Allow);
        assert!(gate.outsiders().is_empty());
        gate.close();
        assert_eq!(gate.outsiders(), HashSet::from([member]));
        assert_ne!(gate.on_connect(&request(member)).await, Access::Allow);
        gate.on_disconnect(member, connected.connection_id());
        assert!(gate.outsiders().is_empty() && gate.clients().is_empty());
    }

    #[test]
    fn the_eleventh_connection_in_a_minute_is_refused() {
        let [member, other] = [1, 2].map(|n| iroh::SecretKey::from_bytes(&[n; 32]).public());
        let gate = RoomGate::new(HashSet::from([member, other]));
        let start = Instant::now();
        let enter = |node, at| gate.enter(request(node).connection_id(), node, at);
        assert!((0..NEW_PER_WINDOW).all(|_| enter(member, start)));
        assert!(!enter(member, start));
        assert!(enter(other, start));
        assert!(enter(member, start + WINDOW));
    }
}
