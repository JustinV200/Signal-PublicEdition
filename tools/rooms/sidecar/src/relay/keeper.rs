//! Keeps a message link to every peer reachable through a member relay, by
//! dialing with the relay as a hint. The relay is never in the endpoint's relay
//! map, so it is used only while we have something open on it.

use std::collections::{HashMap, HashSet};
use std::net::IpAddr;
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::Duration;

use iroh::{EndpointAddr, PublicKey, RelayUrl};
use tokio::sync::{Notify, Semaphore};
use tokio::task::JoinSet;
use tokio::time::{MissedTickBehavior, interval};

use super::pins::Pins;
use crate::net::msg::serve::adopt;
use crate::net::msg::{CODE_IDLE, MSG_ALPN, MsgCtx};

/// Time between rounds. Under the 60 s after which a relay we only dial through
/// drops us.
const KEEP_EVERY: Duration = Duration::from_secs(40);
const DIAL_TIMEOUT: Duration = Duration::from_secs(5);
/// Dials at once through one relay. Each relay has its own slots, so a dead one
/// can't delay the others.
const DIALS_PER_ROUTE: usize = 8;
/// Already-dialed peers tried again per route on each timed round. Small, so the
/// dial rate stays bounded; more than one, so a big room is covered in minutes.
const RETRIES_PER_ROUND: usize = 4;

/// One member relay and the peers to reach through it.
#[derive(Clone)]
pub struct RelayRoute {
    pub relay_url: RelayUrl,
    /// The url's host, which the cert is pinned to.
    pub ip: IpAddr,
    pub cert_der: Vec<u8>,
    pub peers: Vec<PublicKey>,
}

/// The current routes; a change wakes the keeper.
#[derive(Default)]
pub struct Routes {
    list: Mutex<Vec<RelayRoute>>,
    changed: Notify,
}

impl Routes {
    fn lock(&self) -> MutexGuard<'_, Vec<RelayRoute>> {
        // The list is swapped whole; a poisoned lock still holds a whole one.
        self.list.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Swap in a new set of routes and the pins that go with it.
    pub fn replace(&self, routes: Vec<RelayRoute>, pins: &Pins) {
        let mut trusted: HashMap<IpAddr, HashSet<Vec<u8>>> = HashMap::new();
        for route in &routes {
            trusted
                .entry(route.ip)
                .or_default()
                .insert(route.cert_der.clone());
        }
        // Pins first, so no dial of the new list runs without them.
        pins.replace(trusted);
        *self.lock() = routes;
        // `notify_one` keeps a permit, so a change during a round isn't lost.
        self.changed.notify_one();
    }

    fn snapshot(&self) -> Vec<RelayRoute> {
        self.lock().clone()
    }

    /// True while `peer` is still to be reached through `url`.
    fn has(&self, url: &RelayUrl, peer: &PublicKey) -> bool {
        self.lock()
            .iter()
            .any(|r| r.relay_url == *url && r.peers.contains(peer))
    }
}

type Pair = (RelayUrl, PublicKey);

/// Whom to dial now: every peer never dialed before and not linked, plus, on a
/// timed round (`turn`), a few others per route, taken in turn. Any dial keeps us
/// on the relay, and only a few keeps the cost of absent peers low.
///
/// "Dialed before" is remembered by peer, not by url: a member who keeps
/// changing their offer must not make everyone new again.
fn pick(
    routes: &[RelayRoute],
    seen: &HashSet<PublicKey>,
    turn: Option<usize>,
    is_live: impl Fn(&PublicKey) -> bool,
) -> Vec<Pair> {
    let mut picks = Vec::new();
    for route in routes {
        let (old, new): (Vec<&PublicKey>, Vec<&PublicKey>) = route
            .peers
            .iter()
            .filter(|p| !is_live(p))
            .partition(|p| seen.contains(*p));
        picks.extend(new.into_iter().map(|p| (route.relay_url.clone(), *p)));
        if let Some(turn) = turn.filter(|_| !old.is_empty()) {
            let from = turn * RETRIES_PER_ROUND;
            let again = (from..from + RETRIES_PER_ROUND.min(old.len())).map(|i| old[i % old.len()]);
            picks.extend(again.map(|p| (route.relay_url.clone(), *p)));
        }
    }
    picks
}

/// Run until the task is aborted: a timed round now and every 40 s, and on every
/// change a round for new peers only. Rounds never wait for dials.
pub async fn keep_loop(ctx: MsgCtx, routes: Arc<Routes>) {
    // Never pruned: it holds at most the members this PC has ever had routes to.
    let mut seen = HashSet::new();
    let mut slots = HashMap::new();
    // Dropped with this task, which aborts the dials.
    let mut dials = JoinSet::new();
    let mut timer = interval(KEEP_EVERY);
    timer.set_missed_tick_behavior(MissedTickBehavior::Delay);
    let mut turns = 0usize;
    loop {
        // The timer runs on by itself: a change never puts it off or brings it on.
        let turn = tokio::select! {
            _ = timer.tick() => {
                turns += 1;
                Some(turns)
            }
            _ = routes.changed.notified() => None,
        };
        let current = routes.snapshot();
        let picks = pick(&current, &seen, turn, |p| ctx.conns.has_live(p));
        seen.extend(current.iter().flat_map(|r| r.peers.iter().copied()));
        slots.retain(|url, _| current.iter().any(|r| r.relay_url == *url));
        for (url, peer) in picks {
            let slot: &mut Arc<Semaphore> = slots
                .entry(url.clone())
                .or_insert_with(|| Arc::new(Semaphore::new(DIALS_PER_ROUTE)));
            let (ctx, routes, slot) = (ctx.clone(), routes.clone(), slot.clone());
            dials.spawn(async move {
                // The semaphore is never closed.
                let _slot = slot.acquire_owned().await;
                dial(&ctx, &routes, url, peer).await;
            });
        }
        while dials.try_join_next().is_some() {}
    }
}

/// Whether a dial is still worth it: the route hasn't been withdrawn (a member
/// kicked, an offer gone) and nothing else has linked the peer meanwhile.
fn wanted(routes: &Routes, url: &RelayUrl, peer: &PublicKey, live: bool) -> bool {
    !live && routes.has(url, peer)
}

/// Failures are silent: a peer that isn't on the relay is normal.
async fn dial(ctx: &MsgCtx, routes: &Routes, url: RelayUrl, peer: PublicKey) {
    // Asked again here: this dial may have queued for a while.
    if !wanted(routes, &url, &peer, ctx.conns.has_live(&peer)) {
        return;
    }
    let addr = EndpointAddr::new(peer).with_relay_url(url.clone());
    let connect = ctx.endpoint.connect(addr, MSG_ALPN);
    let Ok(Ok(conn)) = tokio::time::timeout(DIAL_TIMEOUT, connect).await else {
        return;
    };
    if wanted(routes, &url, &peer, ctx.conns.has_live(&peer)) {
        adopt(ctx, conn, "out");
    } else {
        conn.close(CODE_IDLE.into(), b"idle");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn route(url: &str, peers: &[PublicKey]) -> RelayRoute {
        RelayRoute {
            relay_url: url.parse().unwrap(),
            ip: "192.0.2.7".parse().unwrap(),
            cert_der: vec![],
            peers: peers.to_vec(),
        }
    }

    #[test]
    fn new_peers_are_all_dialed_known_ones_in_turn_and_only_while_wanted() {
        let peers: Vec<PublicKey> = (1..=8)
            .map(|n| iroh::SecretKey::from_bytes(&[n; 32]).public())
            .collect();
        let (one, two) = ("https://192.0.2.7:7843", "https://192.0.2.7:7844");
        // Six dialed before, one new, one linked.
        let seen = HashSet::from_iter(peers[..6].iter().copied());
        let (new, live) = (peers[6], peers[7]);
        let dialed = |routes: &[RelayRoute], turn| -> Vec<PublicKey> {
            let picks = pick(routes, &seen, turn, |p| *p == live);
            picks.into_iter().map(|(_, peer)| peer).collect()
        };
        let routes = [route(one, &peers)];
        let at = |i: &[usize]| -> Vec<PublicKey> { i.iter().map(|i| peers[*i]).collect() };
        assert_eq!(dialed(&routes, Some(0)), at(&[6, 0, 1, 2, 3]));
        assert_eq!(dialed(&routes, Some(1)), at(&[6, 4, 5, 0, 1]));
        // A changed url resets nothing, and a change alone redials nobody known.
        assert_eq!(dialed(&[route(two, &peers)], None), [new]);
        // Every route gets its own picks, however many another one has.
        let both = [route(one, &peers), route(two, &peers[..1])];
        assert_eq!(dialed(&both, Some(0)), at(&[6, 0, 1, 2, 3, 0]));

        let held = Routes::default();
        held.replace(routes.to_vec(), &Pins::default());
        let url = routes[0].relay_url.clone();
        assert!(wanted(&held, &url, &peers[0], false));
        assert!(!wanted(&held, &url, &peers[0], true));
        held.replace(vec![route(two, &peers)], &Pins::default());
        assert!(!wanted(&held, &url, &peers[0], false));
    }
}
