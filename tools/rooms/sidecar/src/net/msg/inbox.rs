//! Requests waiting for Python: a bounded queue plus the table of requests
//! Python has taken but not yet answered. Each entry holds the oneshot that
//! carries Python's reply back to the stream task that is waiting for it.

use std::collections::{HashMap, VecDeque};
use std::sync::Mutex;
use std::time::Duration;

use iroh::PublicKey;
use tokio::sync::{Notify, oneshot};
use tokio::time::Instant;

use crate::api_types::ApiError;

/// Most requests queued or awaiting a reply at once.
pub const INBOX_CAPACITY: usize = 256;
/// Most requests one peer may have queued or awaiting a reply.
pub const PER_PEER_IN_FLIGHT: usize = 8;
/// Most pair requests (from strangers) queued or awaiting a reply at once, so
/// they can't fill the inbox members use.
pub const PAIR_IN_FLIGHT: usize = 32;
/// How long a request waits for Python's reply before the stream is reset.
pub const REPLY_TTL: Duration = Duration::from_secs(30);

/// A request handed to Python.
#[derive(Clone)]
pub struct InboxItem {
    /// Id to answer with.
    pub id: u64,
    /// Authenticated sender.
    pub node_id: PublicKey,
    /// The request frame.
    pub frame: Vec<u8>,
    /// `direct` or `relay` when it arrived.
    pub path: &'static str,
    /// The rendezvous it came in on; `None` for ordinary message requests.
    pub rendezvous: Option<PublicKey>,
}

/// Why a push was refused.
#[derive(Debug, PartialEq)]
pub enum PushError {
    /// The inbox is at capacity.
    Full,
    /// This peer already has its share in flight.
    PeerBusy,
}

struct Entry {
    item: InboxItem,
    reply: oneshot::Sender<Vec<u8>>,
}

#[derive(Default)]
struct State {
    next_id: u64,
    queued: VecDeque<Entry>,
    pending: HashMap<u64, Entry>,
    per_peer: HashMap<PublicKey, usize>,
    /// Pair items queued or awaiting a reply.
    pair: usize,
}

impl State {
    /// Free the sender's slot, and the pair slot for a pair item.
    fn release(&mut self, item: &InboxItem) {
        if item.rendezvous.is_some() {
            self.pair -= 1;
        }
        if let Some(count) = self.per_peer.get_mut(&item.node_id) {
            *count -= 1;
            if *count == 0 {
                self.per_peer.remove(&item.node_id);
            }
        }
    }
}

/// The inbox. Locks are never held across an await.
pub struct Inbox {
    state: Mutex<State>,
    ready: Notify,
    capacity: usize,
    per_peer: usize,
}

impl Inbox {
    /// An empty inbox with the given limits.
    pub fn new(capacity: usize, per_peer: usize) -> Inbox {
        Inbox {
            state: Mutex::default(),
            ready: Notify::new(),
            capacity,
            per_peer,
        }
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, State> {
        // Every mutation leaves State consistent, so a poisoned lock is safe to reuse.
        self.state.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Queue a request. Returns its id and the receiver for Python's reply.
    pub fn push(
        &self,
        node_id: PublicKey,
        frame: Vec<u8>,
        path: &'static str,
    ) -> Result<(u64, oneshot::Receiver<Vec<u8>>), PushError> {
        self.push_item(node_id, frame, path, None)
    }

    /// Queue a request that came in on a rendezvous. At most `PAIR_IN_FLIGHT`
    /// of these are held at once (over that is `Full`).
    pub fn push_pair(
        &self,
        node_id: PublicKey,
        frame: Vec<u8>,
        path: &'static str,
        rendezvous: PublicKey,
    ) -> Result<(u64, oneshot::Receiver<Vec<u8>>), PushError> {
        self.push_item(node_id, frame, path, Some(rendezvous))
    }

    fn push_item(
        &self,
        node_id: PublicKey,
        frame: Vec<u8>,
        path: &'static str,
        rendezvous: Option<PublicKey>,
    ) -> Result<(u64, oneshot::Receiver<Vec<u8>>), PushError> {
        let mut state = self.lock();
        if rendezvous.is_some() && state.pair >= PAIR_IN_FLIGHT {
            return Err(PushError::Full);
        }
        if state.queued.len() + state.pending.len() >= self.capacity {
            return Err(PushError::Full);
        }
        if state.per_peer.get(&node_id).copied().unwrap_or(0) >= self.per_peer {
            return Err(PushError::PeerBusy);
        }
        state.next_id += 1;
        let id = state.next_id;
        let (reply, receiver) = oneshot::channel();
        *state.per_peer.entry(node_id).or_default() += 1;
        state.pair += usize::from(rendezvous.is_some());
        let item = InboxItem {
            id,
            node_id,
            frame,
            path,
            rendezvous,
        };
        state.queued.push_back(Entry { item, reply });
        drop(state);
        self.ready.notify_one();
        Ok((id, receiver))
    }

    /// The oldest queued request, waiting up to `wait` for one. It moves to
    /// the awaiting-reply table.
    pub async fn next(&self, wait: Duration) -> Option<InboxItem> {
        let deadline = Instant::now() + wait;
        loop {
            if let Some(item) = self.pop() {
                return Some(item);
            }
            // A stored permit can be stale, so after waking we check the queue again.
            tokio::time::timeout_at(deadline, self.ready.notified())
                .await
                .ok()?;
        }
    }

    fn pop(&self) -> Option<InboxItem> {
        let mut state = self.lock();
        let entry = state.queued.pop_front()?;
        let item = entry.item.clone();
        state.pending.insert(item.id, entry);
        Some(item)
    }

    /// Deliver Python's reply to the waiting stream.
    /// 409 when the id is unknown, already answered or expired.
    pub fn reply(&self, id: u64, frame: Vec<u8>) -> Result<(), ApiError> {
        let gone = || ApiError::conflict("unknown or expired inbox id");
        let mut state = self.lock();
        let entry = state.pending.remove(&id).ok_or_else(gone)?;
        state.release(&entry.item);
        drop(state);
        entry.reply.send(frame).map_err(|_| gone())
    }

    /// Drop a request wherever it is. Does nothing when it's already gone,
    /// so the peer count is never released twice.
    pub fn forget(&self, id: u64) {
        let mut state = self.lock();
        let entry = match state.pending.remove(&id) {
            Some(entry) => Some(entry),
            None => state
                .queued
                .iter()
                .position(|e| e.item.id == id)
                .and_then(|at| state.queued.remove(at)),
        };
        if let Some(entry) = entry {
            state.release(&entry.item);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use iroh::SecretKey;

    fn peer(seed: u8) -> PublicKey {
        SecretKey::from_bytes(&[seed; 32]).public()
    }

    #[tokio::test]
    async fn full_inbox_and_busy_peer_are_refused() {
        let inbox = Inbox::new(2, 1);
        assert!(inbox.push(peer(1), vec![1], "direct").is_ok());
        assert_eq!(
            inbox.push(peer(1), vec![1], "direct").unwrap_err(),
            PushError::PeerBusy
        );
        assert!(inbox.push(peer(2), vec![1], "direct").is_ok());
        assert_eq!(
            inbox.push(peer(3), vec![1], "direct").unwrap_err(),
            PushError::Full
        );
        // Two queued items come out; then an empty inbox returns None after the wait.
        assert!(inbox.next(Duration::ZERO).await.is_some());
        assert!(inbox.next(Duration::ZERO).await.is_some());
        assert!(inbox.next(Duration::from_millis(20)).await.is_none());
    }

    #[tokio::test]
    async fn reply_to_unknown_or_forgotten_id_is_refused() {
        let inbox = Inbox::new(4, 4);
        let (id, mut receiver) = inbox.push(peer(1), vec![1], "relay").unwrap();
        // Still queued, not yet taken by Python: unknown.
        assert_eq!(inbox.reply(id, vec![2]).unwrap_err().status, 409);
        let item = inbox.next(Duration::ZERO).await.unwrap();
        inbox.reply(item.id, vec![2]).unwrap();
        assert_eq!(receiver.try_recv().unwrap(), vec![2]);
        // Answered once; a second reply, or one after forget, is refused.
        assert_eq!(inbox.reply(id, vec![3]).unwrap_err().status, 409);
        let (id2, _rx) = inbox.push(peer(1), vec![1], "relay").unwrap();
        inbox.next(Duration::ZERO).await.unwrap();
        inbox.forget(id2);
        inbox.forget(id2);
        assert_eq!(inbox.reply(id2, vec![3]).unwrap_err().status, 409);
    }

    #[tokio::test]
    async fn pair_items_are_capped_and_tagged() {
        let inbox = Inbox::new(256, 256);
        let rendezvous = peer(200);
        // Keep the receivers: a reply to a dropped one is refused.
        let mut waiting = Vec::new();
        for seed in 0..PAIR_IN_FLIGHT as u8 {
            waiting.push(
                inbox
                    .push_pair(peer(seed), vec![1], "relay", rendezvous)
                    .unwrap(),
            );
        }
        let full = inbox.push_pair(peer(100), vec![1], "relay", rendezvous);
        assert_eq!(full.unwrap_err(), PushError::Full);
        // Ordinary messages still fit, and a reply frees a pair slot.
        assert!(inbox.push(peer(101), vec![1], "relay").is_ok());
        let item = inbox.next(Duration::ZERO).await.unwrap();
        assert_eq!(item.rendezvous, Some(rendezvous));
        inbox.reply(item.id, vec![2]).unwrap();
        assert!(
            inbox
                .push_pair(peer(100), vec![1], "relay", rendezvous)
                .is_ok()
        );
    }
}
