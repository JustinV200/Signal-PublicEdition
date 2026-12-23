//! The `/v1/member_relay/*` routes: start, stop, list and the routes to keep.

use serde_json::{Value, json};

use super::routes::{parse_body, to_reply};
use crate::api_relay::{RelayStartRequest, RelayStarted, RelayStopRequest, RoutesRequest};
use crate::api_types::ApiError;
use crate::app::App;

/// Run one authenticated member relay request. Anything else is a 404.
pub(super) async fn dispatch(method: &str, path: &str, body: &[u8], app: &App) -> (u16, Value) {
    match (method, path) {
        ("POST", "/v1/member_relay/start") => to_reply(start(body, app).await),
        ("POST", "/v1/member_relay/stop") => to_reply(stop(body, app).await),
        ("GET", "/v1/member_relay/list") => to_reply(Ok(json!({
            "relays": app.relay_list().await,
            "used_bytes": app.relay_used_bytes(),
        }))),
        ("POST", "/v1/member_relay/routes") => to_reply(routes(body, app).await),
        _ => (404, json!({"error": "unknown route"})),
    }
}

async fn start(body: &[u8], app: &App) -> Result<RelayStarted, ApiError> {
    app.relay_start(parse_body::<RelayStartRequest>(body)?)
        .await
}

async fn stop(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let stopped = app
        .relay_stop(parse_body::<RelayStopRequest>(body)?)
        .await?;
    Ok(json!({"stopped": stopped}))
}

async fn routes(body: &[u8], app: &App) -> Result<Value, ApiError> {
    let count = app.relay_routes(parse_body::<RoutesRequest>(body)?).await?;
    Ok(json!({"routes": count}))
}
