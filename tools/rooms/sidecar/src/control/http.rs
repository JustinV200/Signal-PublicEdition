//! Strict HTTP/1.1 request reader and response writer for the control API.
//! Any deviation (malformed line, too many or too long headers, bad auth,
//! bad body length) is an `Err`; the caller then drops the socket silently.

use tokio::io::{AsyncBufRead, AsyncBufReadExt, AsyncReadExt, AsyncWrite, AsyncWriteExt};

use crate::token::token_matches;

/// Longest request or header line, in bytes.
const MAX_LINE: usize = 8 * 1024;
/// Most headers per request.
const MAX_HEADERS: usize = 50;
/// Largest body of an ordinary route, in bytes.
const MAX_BODY: usize = 65536;
/// Largest body of a route that carries a frame (1 MiB of base64 plus JSON).
const MAX_FRAME_BODY: usize = 1_572_864;

/// A request that passed the format and auth checks.
pub struct Request {
    /// `GET` or `POST`.
    pub method: String,
    /// The request path, e.g. `/v1/status`.
    pub path: String,
    /// The body (empty unless POST with a Content-Length).
    pub body: Vec<u8>,
}

/// Read one line capped at `MAX_LINE`, without its line ending.
async fn read_line<R: AsyncBufRead + Unpin>(reader: &mut R) -> Result<String, ()> {
    let mut buf = Vec::new();
    let read = reader
        .take(MAX_LINE as u64 + 1)
        .read_until(b'\n', &mut buf)
        .await
        .map_err(|_| ())?;
    if read == 0 || buf.len() > MAX_LINE || buf.last() != Some(&b'\n') {
        return Err(());
    }
    buf.pop();
    if buf.last() == Some(&b'\r') {
        buf.pop();
    }
    String::from_utf8(buf).map_err(|_| ())
}

/// Parse `METHOD SP PATH SP HTTP/1.1` into (method, path).
fn parse_request_line(line: &str) -> Result<(String, String), ()> {
    let mut parts = line.split(' ');
    match (parts.next(), parts.next(), parts.next(), parts.next()) {
        (Some(method @ ("GET" | "POST")), Some(path), Some("HTTP/1.1"), None)
            if path.starts_with('/') =>
        {
            Ok((method.to_string(), path.to_string()))
        }
        _ => Err(()),
    }
}

/// Header values the sidecar cares about.
#[derive(Default)]
struct Headers {
    authorization: Option<String>,
    content_length: Option<String>,
}

/// Read headers up to the blank line; duplicates and chunked bodies are refused.
async fn read_headers<R: AsyncBufRead + Unpin>(reader: &mut R) -> Result<Headers, ()> {
    let mut headers = Headers::default();
    for _ in 0..=MAX_HEADERS {
        let line = read_line(reader).await?;
        if line.is_empty() {
            return Ok(headers);
        }
        let (name, value) = line.split_once(':').ok_or(())?;
        let slot = match name.to_ascii_lowercase().as_str() {
            "authorization" => &mut headers.authorization,
            "content-length" => &mut headers.content_length,
            "transfer-encoding" => return Err(()),
            _ => continue,
        };
        if slot.replace(value.trim().to_string()).is_some() {
            return Err(());
        }
    }
    Err(())
}

/// True when the Authorization header is exactly `Bearer <token>`.
fn is_authorized(header: Option<&str>, token: &str) -> bool {
    header
        .and_then(|h| h.strip_prefix("Bearer "))
        .is_some_and(|given| token_matches(given.as_bytes(), token.as_bytes()))
}

/// The body cap for a route: frame routes get 1.5 MiB, the rest 64 KiB.
fn body_cap(path: &str) -> usize {
    match path {
        "/v1/send" | "/v1/inbox/reply" => MAX_FRAME_BODY,
        _ => MAX_BODY,
    }
}

/// Decimal Content-Length within `cap` (absent means 0).
fn body_length(header: Option<&str>, cap: usize) -> Result<usize, ()> {
    let Some(text) = header else { return Ok(0) };
    if text.is_empty() || !text.bytes().all(|b| b.is_ascii_digit()) {
        return Err(());
    }
    text.parse::<usize>().ok().filter(|n| *n <= cap).ok_or(())
}

/// Read and check one request. Auth is checked before any body byte is read.
pub async fn read_request<R: AsyncBufRead + Unpin>(
    reader: &mut R,
    token: &str,
) -> Result<Request, ()> {
    let (method, path) = parse_request_line(&read_line(reader).await?)?;
    let headers = read_headers(reader).await?;
    if !is_authorized(headers.authorization.as_deref(), token) {
        return Err(());
    }
    let length = body_length(headers.content_length.as_deref(), body_cap(&path))?;
    if method == "GET" && length > 0 {
        return Err(());
    }
    let mut body = vec![0u8; length];
    reader.read_exact(&mut body).await.map_err(|_| ())?;
    Ok(Request { method, path, body })
}

/// Write a JSON reply and close; errors are ignored (the peer is gone).
pub async fn write_response<W: AsyncWrite + Unpin>(
    writer: &mut W,
    status: u16,
    body: &serde_json::Value,
) {
    let reason = match status {
        200 => "OK",
        400 => "Bad Request",
        404 => "Not Found",
        409 => "Conflict",
        _ => "Bad Gateway",
    };
    let body = body.to_string();
    let head = format!(
        "HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        body.len()
    );
    let _ = writer.write_all(head.as_bytes()).await;
    let _ = writer.write_all(body.as_bytes()).await;
    let _ = writer.shutdown().await;
}
