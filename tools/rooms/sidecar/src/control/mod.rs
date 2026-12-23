//! The loopback control API: accept connections, read one strict request each,
//! answer, close. Malformed or unauthenticated requests get no reply at all.

mod http;
mod pair_routes;
mod relay_routes;
mod routes;

use std::sync::Arc;
use std::time::Duration;

use tokio::io::BufReader;
use tokio::net::{TcpListener, TcpStream};

use crate::app::App;

/// A request must arrive complete within this long.
const REQUEST_TIMEOUT: Duration = Duration::from_secs(10);

/// Pause after a failed accept so a persistent error (out of fds) can't spin a core.
const ACCEPT_RETRY_DELAY: Duration = Duration::from_millis(100);

/// Serve the control API on `listener` until the task is dropped.
/// The listener must be bound to 127.0.0.1 by the caller.
pub async fn serve(listener: TcpListener, app: Arc<App>) {
    loop {
        let Ok((stream, _)) = listener.accept().await else {
            tokio::time::sleep(ACCEPT_RETRY_DELAY).await;
            continue;
        };
        tokio::spawn(handle(stream, app.clone()));
    }
}

/// One connection: on any read error or timeout the stream is just dropped.
async fn handle(stream: TcpStream, app: Arc<App>) {
    let mut reader = BufReader::new(stream);
    let read = tokio::time::timeout(
        REQUEST_TIMEOUT,
        http::read_request(&mut reader, app.token()),
    );
    let Ok(Ok(request)) = read.await else { return };
    let (status, body) =
        routes::dispatch(&request.method, &request.path, &request.body, &app).await;
    http::write_response(reader.get_mut(), status, &body).await;
}
