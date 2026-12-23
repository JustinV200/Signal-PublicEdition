//! The rendezvous calls on `App`: open and close a pairing endpoint, and dial
//! one from the main endpoint. A child of `app` so it can see `App`'s fields.

use super::App;
use crate::api_msg::{SendReply, SendRequest};
use crate::api_pair::{CloseRequest, OpenReply, OpenRequest, check_pair_frame};
use crate::api_types::ApiError;
use crate::net::rendezvous::PairEnv;
use crate::net::rendezvous::dial::dial;

impl App {
    /// Open a rendezvous endpoint with the caller's key for `ttl_s`.
    /// 409 before start, a duplicate key or 16 open; 400 for our own key; 502 on bind failure.
    pub async fn rendezvous_open(&self, request: OpenRequest) -> Result<OpenReply, ApiError> {
        let job = request.validate()?;
        let (cfg, own_id) = {
            let running = self.running.lock().await;
            let run = running
                .as_ref()
                .ok_or_else(|| ApiError::conflict("not started"))?;
            (run.start_cfg.clone(), run.endpoint.id())
        };
        if iroh::SecretKey::from_bytes(&job.secret_key).public() == own_id {
            return Err(ApiError::bad("secret_key is the endpoint's own"));
        }
        let env = PairEnv {
            cfg,
            mode: self.mode,
            inbox: self.inbox.clone(),
        };
        self.rendezvous.open(env, job).await
    }

    /// Dial a rendezvous from the main endpoint and return its reply. 409
    /// before start, 400 for our own id or an oversize frame, 502 on network failure.
    pub async fn rendezvous_dial(&self, request: SendRequest) -> Result<SendReply, ApiError> {
        let job = request.validate()?;
        check_pair_frame(&job)?;
        let endpoint = {
            let running = self.running.lock().await;
            let run = running
                .as_ref()
                .ok_or_else(|| ApiError::conflict("not started"))?;
            run.endpoint.clone()
        };
        if job.target.node_id == endpoint.id() {
            return Err(ApiError::bad("node_id is our own"));
        }
        dial(&endpoint, job).await
    }

    /// Close a rendezvous; false when it wasn't open.
    pub async fn rendezvous_close(&self, request: CloseRequest) -> Result<bool, ApiError> {
        let id = request.validate()?;
        Ok(self.rendezvous.close(&id).await)
    }
}
