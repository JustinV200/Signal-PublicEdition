//! What a finished iroh connection tells us: key-exchange group, path kind, rtt.

use std::time::Duration;

use iroh::endpoint::Connection;

/// How long to wait for a direct path to appear after the exchange.
const DIRECT_WAIT: Duration = Duration::from_millis(3000);

/// Debug name of the negotiated key-exchange group (`X25519MLKEM768` when
/// post-quantum), or `"unknown"` when the handshake data can't be read.
pub fn kx_name(conn: &Connection) -> String {
    conn.handshake_data()
        .and_then(|data| data.downcast::<noq::crypto::rustls::HandshakeData>().ok())
        .and_then(|data| data.negotiated_key_exchange_group)
        .map_or_else(|| "unknown".to_string(), |group| format!("{group:?}"))
}

/// The selected path's kind (`"direct"` or `"relay"`) and its rtt in ms.
///
/// With `wait_direct`, first waits up to 3 s for an IP path to be selected
/// (hole-punching finishes after the first bytes flow).
pub async fn path_and_rtt(conn: &Connection, wait_direct: bool) -> (&'static str, u64) {
    if wait_direct {
        let mut stream = conn.paths_stream();
        // A timeout just means we report whatever path is selected now.
        let _ = tokio::time::timeout(
            DIRECT_WAIT,
            stream.wait_any(|p| p.is_selected() && p.is_ip()),
        )
        .await;
    }
    selected_path_and_rtt(conn).unwrap_or(("relay", 0))
}

/// The selected path's kind (`"direct"` or `"relay"`) and rtt in ms right now,
/// or `None` when no path is selected. Cheap and synchronous.
pub fn selected_path_and_rtt(conn: &Connection) -> Option<(&'static str, u64)> {
    let paths = conn.paths();
    paths
        .iter()
        .find(|p| p.is_selected())
        .map(|p| (path_kind(p.is_ip()), p.rtt().as_millis() as u64))
}

/// The selected path's kind right now, or `None` when no path is selected.
/// Used to refresh a seen peer's label when listed.
pub fn selected_path_kind(conn: &Connection) -> Option<&'static str> {
    selected_path_and_rtt(conn).map(|p| p.0)
}

fn path_kind(is_ip: bool) -> &'static str {
    if is_ip { "direct" } else { "relay" }
}
