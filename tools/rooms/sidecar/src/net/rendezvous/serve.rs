//! A rendezvous endpoint's accept loop. No admission check: strangers who know
//! the code are the point. Each request frame goes to Python's inbox tagged as
//! a pair request, and Python's reply goes back on the same stream.

use std::sync::Arc;
use std::time::Duration;

use iroh::endpoint::{Connection, ReadToEndError, RecvStream, SendStream};
use iroh::{Endpoint, PublicKey};
use tokio::sync::Semaphore;

use super::PAIR_ALPN;
use crate::api_pair::MAX_PAIR_FRAME_BYTES;
use crate::net::link_info::selected_path_and_rtt;
use crate::net::msg::inbox::{Inbox, PushError};
use crate::net::msg::serve::{reset, write_python_reply};
use crate::net::msg::{CODE_BUSY, CODE_IDLE, CODE_TOO_LARGE};

/// Most links one rendezvous serves at once.
const MAX_PAIR_LINKS: usize = 8;
/// A link is closed after this long; the joiner redials per call anyway.
const PAIR_LINK_LIFETIME: Duration = Duration::from_secs(60);
/// QUIC close code: an ALPN we don't speak.
const CLOSE_UNKNOWN_ALPN: u32 = 5;

/// Accept connections until the endpoint closes.
pub async fn accept_loop(endpoint: Endpoint, rendezvous: PublicKey, inbox: Arc<Inbox>) {
    let slots = Arc::new(Semaphore::new(MAX_PAIR_LINKS));
    while let Some(incoming) = endpoint.accept().await {
        let Ok(slot) = slots.clone().try_acquire_owned() else {
            incoming.refuse();
            continue;
        };
        let inbox = inbox.clone();
        tokio::spawn(async move {
            let Ok(conn) = incoming.await else { return };
            if conn.alpn() != PAIR_ALPN {
                conn.close(CLOSE_UNKNOWN_ALPN.into(), b"unknown alpn");
                return;
            }
            // The slot is kept for the link's whole (bounded) life.
            let _slot = slot;
            let served = serve_link(&conn, rendezvous, &inbox);
            let _ = tokio::time::timeout(PAIR_LINK_LIFETIME, served).await;
            conn.close(CODE_IDLE.into(), b"rendezvous link lifetime");
        });
    }
}

async fn serve_link(conn: &Connection, rendezvous: PublicKey, inbox: &Arc<Inbox>) {
    while let Ok((send, recv)) = conn.accept_bi().await {
        let (conn, inbox) = (conn.clone(), inbox.clone());
        tokio::spawn(handle_stream(conn, rendezvous, inbox, send, recv));
    }
}

/// One request: read, queue as a pair item, wait for Python, answer.
async fn handle_stream(
    conn: Connection,
    rendezvous: PublicKey,
    inbox: Arc<Inbox>,
    mut send: SendStream,
    mut recv: RecvStream,
) {
    let frame = match recv.read_to_end(MAX_PAIR_FRAME_BYTES).await {
        Ok(frame) if !frame.is_empty() => frame,
        Err(ReadToEndError::TooLong) => {
            return conn.close(CODE_TOO_LARGE.into(), b"frame too large");
        }
        Ok(_) => return reset(&mut send, CODE_TOO_LARGE),
        Err(_) => return,
    };
    let path = selected_path_and_rtt(&conn).map_or("relay", |p| p.0);
    let pushed = inbox.push_pair(conn.remote_id(), frame, path, rendezvous);
    let (id, reply) = match pushed {
        Ok(pushed) => pushed,
        Err(PushError::Full | PushError::PeerBusy) => return reset(&mut send, CODE_BUSY),
    };
    write_python_reply(&inbox, id, reply, &mut send).await;
}
