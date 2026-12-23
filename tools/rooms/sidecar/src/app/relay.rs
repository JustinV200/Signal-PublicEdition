//! The member relay calls on `App`. A child of `app` so it can see `App`'s fields.

use super::App;
use crate::api_relay::{
    RelayEntry, RelayStartRequest, RelayStarted, RelayStopRequest, RoutesRequest,
};
use crate::api_types::ApiError;

impl App {
    /// Run (or replace) a room's relay. 409 before start or for a fifth room,
    /// 400 for a bad field, 502 when the port can't be opened.
    pub async fn relay_start(&self, request: RelayStartRequest) -> Result<RelayStarted, ApiError> {
        let job = request.validate()?;
        // A replaced relay is closed first, without the `running` lock: closing
        // can take seconds, and `/v1/status` and `/v1/send` wait on that lock.
        if self.running.lock().await.is_some() {
            self.relay_hub.stop(&job.room_id).await;
        }
        // Held across the start, so `shutdown` can't slip between check and open.
        let running = self.running.lock().await;
        if running.is_none() {
            return Err(ApiError::conflict("not started"));
        }
        self.relay_hub.start(job).await
    }

    /// Stop a room's relay; false when it wasn't running.
    pub async fn relay_stop(&self, request: RelayStopRequest) -> Result<bool, ApiError> {
        let room_id = request.validate()?;
        Ok(self.relay_hub.stop(&room_id).await)
    }

    /// The running relays (none before start).
    pub async fn relay_list(&self) -> Vec<RelayEntry> {
        self.relay_hub.list().await
    }

    /// Bytes all room relays have carried since this sidecar started.
    pub fn relay_used_bytes(&self) -> u64 {
        self.relay_hub.used_bytes()
    }

    /// Replace every route and cert pin; returns how many routes. 409 before start.
    pub async fn relay_routes(&self, request: RoutesRequest) -> Result<usize, ApiError> {
        let routes = request.validate()?;
        if self.running.lock().await.is_none() {
            return Err(ApiError::conflict("not started"));
        }
        let count = routes.len();
        self.routes.replace(routes, &self.pins);
        Ok(count)
    }
}
