//! Signal rooms' iroh sidecar: networking only, no keys of its own.
//! The rooms daemon starts it, hands it an endpoint key over a token-gated
//! loopback API, and uses it to swap signed hellos and carry opaque message
//! frames with other installs.

pub mod api_msg;
pub mod api_pair;
pub mod api_relay;
pub mod api_types;
pub mod app;
pub mod args;
pub mod control;
pub mod net;
pub mod relay;
pub mod state_file;
pub mod token;

use std::path::PathBuf;
use std::sync::Arc;

use tokio::io::AsyncReadExt;
use tokio::net::TcpListener;

use app::{App, NetMode};

/// Bind the control API, publish port and token in the state file, and serve
/// until stdin reaches EOF (the daemon died or closed us), then exit 0.
///
/// Errors with a short message when the listener or state file can't be set up.
pub async fn run(state_file: PathBuf) -> Result<(), String> {
    let listener = TcpListener::bind("127.0.0.1:0")
        .await
        .map_err(|e| format!("can't bind the control port: {e}"))?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let token = token::new_token();
    state_file::write_state_file(&state_file, port, &token, std::process::id())
        .map_err(|e| format!("can't write the state file: {e}"))?;
    // main always uses the real network; LoopbackOnly is for tests.
    let app = Arc::new(App::new(token, NetMode::N0));
    tokio::spawn(exit_on_stdin_eof(app.clone()));
    eprintln!("signal-iroh-sidecar: control api on 127.0.0.1:{port}");
    control::serve(listener, app).await;
    Ok(())
}

/// Parent-death detection: the daemon holds our stdin and never writes, so EOF
/// (or a read error) means it is gone. Close the endpoint and exit.
async fn exit_on_stdin_eof(app: Arc<App>) {
    let mut stdin = tokio::io::stdin();
    let mut buf = [0u8; 256];
    while matches!(stdin.read(&mut buf).await, Ok(n) if n > 0) {}
    app.shutdown().await;
    std::process::exit(0);
}
