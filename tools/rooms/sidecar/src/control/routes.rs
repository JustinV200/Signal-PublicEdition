//! Maps (method, path) to an `App` call and turns the result into (status, JSON).

use serde::de::DeserializeOwned;
use serde_json::{Value, json};

use super::{pair_routes, relay_routes};
use crate::api_msg::{AdmitRequest, InboxNextRequest, InboxReplyRequest, SendRequest};
use crate::api_types::{ApiError, HelloRequest, StartRequest};
use crate::app::App;

/// The body must be a JSON object that fits the route's shape.
/// The message is fixed words: serde's own errors can echo field values.
pub(super) fn parse_body<T: DeserializeOwned>(body: &[u8]) -> Result<T, ApiError> {
    let value: Value =
        serde_json::from_slice(body).map_err(|_| ApiError::bad("body isn't JSON"))?;
    if !value.is_object() {
        return Err(ApiError::bad("body must be a JSON object"));
    }
    serde_json::from_value(value)
        .map_err(|_| ApiError::bad("body has missing, unknown or mistyped fields"))
}

pub(super) fn to_reply<T: serde::Serialize>(result: Result<T, ApiError>) -> (u16, Value) {
    match result {
        Ok(reply) => (200, serde_json::to_value(reply).unwrap_or(Value::Null)),
        Err(error) => (error.status, json!({"error": error.message})),
    }
}

/// Run one authenticated request. Unknown path or wrong method is a 404.
pub async fn dispatch(method: &str, path: &str, body: &[u8], app: &App) -> (u16, Value) {
    match (method, path) {
        ("POST", "/v1/start") => to_reply(start(body, app).await),
        ("GET", "/v1/status") => to_reply(Ok(app.status().await)),
        ("POST", "/v1/hello") => to_reply(hello(body, app).await),
        ("GET", "/v1/peers") => to_reply(Ok(app.peers().await)),
        ("POST", "/v1/send") => to_reply(send(body, app).await),
        ("POST", "/v1/inbox/next") => to_reply(inbox_next(body, app).await),
        ("POST", "/v1/inbox/reply") => to_reply(inbox_reply(body, app)),
        ("POST", "/v1/admit") => to_reply(admit(body, app)),
        ("GET", "/v1/links") => to_reply(Ok(app.links().await)),
        (_, p) if p.starts_with("/v1/rendezvous/") => {
            pair_routes::dispatch(method, path, body, app).await
        }
        (_, p) if p.starts_with("/v1/member_relay/") => {
            relay_routes::dispatch(method, path, body, app).await
        }
        _ => (404, json!({"error": "unknown route"})),
    }
}

async fn start(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let config = parse_body::<StartRequest>(body)?.validate()?;
    Ok(json!({"node_id": app.start(config).await?}))
}

async fn hello(body: &[u8], app: &App) -> Result<crate::api_types::HelloReply, ApiError> {
    app.hello(parse_body::<HelloRequest>(body)?).await
}

async fn send(body: &[u8], app: &App) -> Result<crate::api_msg::SendReply, ApiError> {
    app.send(parse_body::<SendRequest>(body)?).await
}

/// An empty inbox answers `{}` so Python can tell "nothing yet" from a request.
async fn inbox_next(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let item = app
        .inbox_next(parse_body::<InboxNextRequest>(body)?)
        .await?;
    Ok(item.map_or_else(|| json!({}), |item| json!(item)))
}

fn inbox_reply(body: &[u8], app: &App) -> Result<Value, ApiError> {
    app.inbox_reply(parse_body::<InboxReplyRequest>(body)?)?;
    Ok(json!({}))
}

fn admit(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let count = app.admit(parse_body::<AdmitRequest>(body)?)?;
    Ok(json!({"admitted": count}))
}
