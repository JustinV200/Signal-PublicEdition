//! The `/v1/rendezvous/*` routes: open, dial and close a pairing endpoint.

use serde_json::{Value, json};

use super::routes::{parse_body, to_reply};
use crate::api_msg::{SendReply, SendRequest};
use crate::api_pair::{CloseRequest, OpenReply, OpenRequest};
use crate::api_types::ApiError;
use crate::app::App;

/// Run one authenticated rendezvous request. Anything else is a 404.
pub(super) async fn dispatch(method: &str, path: &str, body: &[u8], app: &App) -> (u16, Value) {
    match (method, path) {
        ("POST", "/v1/rendezvous/open") => to_reply(open(body, app).await),
        ("POST", "/v1/rendezvous/dial") => to_reply(dial(body, app).await),
        ("POST", "/v1/rendezvous/close") => to_reply(close(body, app).await),
        _ => (404, json!({"error": "unknown route"})),
    }
}

async fn open(body: &[u8], app: &App) -> Result<OpenReply, ApiError> {
    app.rendezvous_open(parse_body::<OpenRequest>(body)?).await
}

async fn dial(body: &[u8], app: &App) -> Result<SendReply, ApiError> {
    app.rendezvous_dial(parse_body::<SendRequest>(body)?).await
}

async fn close(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let closed = app
        .rendezvous_close(parse_body::<CloseRequest>(body)?)
        .await?;
    Ok(json!({"closed": closed}))
}
