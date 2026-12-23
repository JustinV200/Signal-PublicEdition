//! Writes `{port, token, pid}` into the state file the daemon prepared.
//! Written in place (never renamed) so the owner-only ACL the daemon set survives.

use std::fs::OpenOptions;
use std::io::{self, Write};
use std::path::Path;

/// Write the state file: open write+truncate+create (mode 0600 on unix).
///
/// Errors with the underlying I/O error (missing directory, no permission).
pub fn write_state_file(path: &Path, port: u16, token: &str, pid: u32) -> io::Result<()> {
    let body = serde_json::json!({"port": port, "token": token, "pid": pid}).to_string();
    let mut options = OpenOptions::new();
    options.write(true).truncate(true).create(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let mut file = options.open(path)?;
    file.write_all(body.as_bytes())?;
    file.flush()
}
