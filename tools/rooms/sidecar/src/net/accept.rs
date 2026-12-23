//! The accept loop: take every incoming connection and route it by ALPN to the
//! hello answerer or the message transport.

use std::sync::{Arc, Mutex};
use std::time::Duration;

use iroh::Endpoint;
use tokio::sync::Semaphore;

use super::endpoint::HELLO_ALPN;
use super::hello::answer;
use super::msg::serve::adopt_inbound;
use super::msg::{MSG_ALPN, MsgCtx};
use super::peers::SeenPeers;

/// Per-connection budget for a hello handler.
const ACCEPT_TIMEOUT: Duration = Duration::from_secs(10);
/// Most connections being set up or greeted at once.
const MAX_CONCURRENT_HELLOS: usize = 32;
/// QUIC close code: the handler ran out of time.
const CLOSE_TIMEOUT: u32 = 3;
/// QUIC close code: an ALPN we don't speak.
const CLOSE_UNKNOWN_ALPN: u32 = 5;

/// Accept connections until the endpoint closes. Hello dialers get `hello`
/// (and are remembered in `peers`); message links go to `msg`.
pub async fn accept_loop(
    endpoint: Endpoint,
    hello: Arc<Vec<u8>>,
    peers: Arc<Mutex<SeenPeers>>,
    msg: MsgCtx,
) {
    let slots = Arc::new(Semaphore::new(MAX_CONCURRENT_HELLOS));
    while let Some(incoming) = endpoint.accept().await {
        let (hello, peers, msg) = (hello.clone(), peers.clone(), msg.clone());
        let Ok(slot) = slots.clone().try_acquire_owned() else {
            // Cheaper than a handler task, and the dialer sees a clean refusal.
            incoming.refuse();
            continue;
        };
        tokio::spawn(async move {
            let Ok(conn) = incoming.await else { return };
            if conn.alpn() == HELLO_ALPN {
                let _slot = slot;
                let handled = tokio::time::timeout(
                    ACCEPT_TIMEOUT,
                    answer(&conn, &hello, &peers, &msg.admission),
                )
                .await;
                if handled.is_err() {
                    conn.close(CLOSE_TIMEOUT.into(), b"timeout");
                }
            } else if conn.alpn() == MSG_ALPN {
                // The slot only guards the handshake; a link lives for a minute or more.
                drop(slot);
                adopt_inbound(msg, conn);
            } else {
                conn.close(CLOSE_UNKNOWN_ALPN.into(), b"unknown alpn");
            }
        });
    }
}
