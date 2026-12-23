//! The sidecar's state: the control token plus (once started) the iroh endpoint.
//! Routes call these methods; tests drive the same `App` the binary uses.

use std::sync::{Arc, Mutex};
use std::time::Duration;

use data_encoding::{BASE64, HEXLOWER};
use iroh::Endpoint;
use tokio::sync::Mutex as AsyncMutex;
use tokio::task::JoinHandle;

use crate::api_msg::{
    AdmitRequest, InboxItemReply, InboxNextRequest, InboxReplyRequest, LinksReply, SendReply,
    SendRequest,
};
use crate::api_types::{ApiError, HelloReply, HelloRequest, PeersReply, StartConfig, StatusReply};
use crate::net::accept::accept_loop;
pub use crate::net::endpoint::NetMode;
use crate::net::endpoint::bind_endpoint;
use crate::net::hello::dial_hello;
use crate::net::msg::admit::Admission;
use crate::net::msg::conns::{Conns, sweep_loop};
use crate::net::msg::inbox::{INBOX_CAPACITY, Inbox, PER_PEER_IN_FLIGHT};
use crate::net::msg::{MsgCtx, send::send};
use crate::net::peers::SeenPeers;
use crate::net::rendezvous::Rendezvous;
use crate::relay::{Pins, RelayHub, Routes, keep_loop};

mod pair;
mod relay;

/// How long shutdown waits for the endpoint to close.
const CLOSE_TIMEOUT: Duration = Duration::from_secs(2);

/// Everything that exists only after `/v1/start`.
struct Running {
    endpoint: Endpoint,
    relay_only: bool,
    hello: Arc<Vec<u8>>,
    peers: Arc<Mutex<SeenPeers>>,
    msg: MsgCtx,
    /// The start request minus the hello, for binding rendezvous endpoints.
    start_cfg: Arc<StartConfig>,
    accept_task: JoinHandle<()>,
    sweep_task: JoinHandle<()>,
    /// Keeps the links that go through member relays.
    keep_task: JoinHandle<()>,
}

/// The sidecar's shared state. Starts keyless: no endpoint until `start`.
pub struct App {
    token: String,
    mode: NetMode,
    running: AsyncMutex<Option<Running>>,
    // Made here, not at start, so /v1/admit and /v1/inbox/next work before start.
    admission: Arc<Admission>,
    inbox: Arc<Inbox>,
    rendezvous: Arc<Rendezvous>,
    relay_hub: Arc<RelayHub>,
    routes: Arc<Routes>,
    pins: Pins,
}

impl App {
    /// A new, not-yet-started app guarded by `token`.
    pub fn new(token: String, mode: NetMode) -> App {
        App {
            token,
            mode,
            running: AsyncMutex::new(None),
            admission: Arc::default(),
            inbox: Arc::new(Inbox::new(INBOX_CAPACITY, PER_PEER_IN_FLIGHT)),
            rendezvous: Arc::default(),
            relay_hub: Arc::default(),
            routes: Arc::default(),
            pins: Pins::default(),
        }
    }

    /// The control token requests must present.
    pub fn token(&self) -> &str {
        &self.token
    }

    /// Bind the endpoint and start accepting hellos; returns our node id.
    /// 409 if already started, 502 if the endpoint can't bind.
    pub async fn start(&self, mut cfg: StartConfig) -> Result<String, ApiError> {
        let mut running = self.running.lock().await;
        if running.is_some() {
            return Err(ApiError::conflict("already started"));
        }
        let endpoint = bind_endpoint(&cfg, self.mode, &self.pins)
            .await
            .map_err(ApiError::network)?;
        let hello = Arc::new(std::mem::take(&mut cfg.hello));
        let relay_only = cfg.relay_only;
        let peers = Arc::new(Mutex::new(SeenPeers::default()));
        let msg = MsgCtx {
            endpoint: endpoint.clone(),
            conns: Arc::new(Conns::default()),
            inbox: self.inbox.clone(),
            admission: self.admission.clone(),
        };
        let accept_task = tokio::spawn(accept_loop(
            endpoint.clone(),
            hello.clone(),
            peers.clone(),
            msg.clone(),
        ));
        let sweep_task = tokio::spawn(sweep_loop(msg.conns.clone()));
        let keep_task = tokio::spawn(keep_loop(msg.clone(), self.routes.clone()));
        let node_id = HEXLOWER.encode(endpoint.id().as_bytes());
        *running = Some(Running {
            endpoint,
            relay_only,
            hello,
            peers,
            msg,
            start_cfg: Arc::new(cfg),
            accept_task,
            sweep_task,
            keep_task,
        });
        Ok(node_id)
    }

    /// Current state for `GET /v1/status`.
    pub async fn status(&self) -> StatusReply {
        let running = self.running.lock().await;
        let Some(run) = running.as_ref() else {
            return StatusReply::default();
        };
        let addr = run.endpoint.addr();
        StatusReply {
            started: true,
            node_id: Some(run.endpoint.id().to_string()),
            home_relay: addr.relay_urls().next().map(|u| u.to_string()),
            direct_addrs: addr.ip_addrs().map(|a| a.to_string()).collect(),
            relay_only: run.relay_only,
        }
    }

    /// Dial a peer and swap hellos. 409 before start, 400 for our own id, 502 on network failure.
    pub async fn hello(&self, request: HelloRequest) -> Result<HelloReply, ApiError> {
        let target = request.validate()?;
        // Clone what we need so the lock isn't held during the (slow) dial.
        let (endpoint, hello, relay_only) = {
            let running = self.running.lock().await;
            let run = running
                .as_ref()
                .ok_or_else(|| ApiError::conflict("not started"))?;
            (run.endpoint.clone(), run.hello.clone(), run.relay_only)
        };
        if target.node_id == endpoint.id() {
            return Err(ApiError::bad("node_id is our own"));
        }
        dial_hello(&endpoint, target, &hello, relay_only).await
    }

    /// Peers that greeted us, newest first.
    pub async fn peers(&self) -> PeersReply {
        let running = self.running.lock().await;
        let peers = running
            .as_ref()
            .and_then(|run| run.peers.lock().ok().map(|seen| seen.newest_first()))
            .unwrap_or_default();
        PeersReply { peers }
    }

    /// The message context once started.
    async fn msg_ctx(&self) -> Option<MsgCtx> {
        self.running
            .lock()
            .await
            .as_ref()
            .map(|run| run.msg.clone())
    }

    /// Send one frame and return the peer's reply. 409 before start, 400 for
    /// our own id, 502 on any network failure.
    pub async fn send(&self, request: SendRequest) -> Result<SendReply, ApiError> {
        let job = request.validate()?;
        let ctx = self
            .msg_ctx()
            .await
            .ok_or_else(|| ApiError::conflict("not started"))?;
        if job.target.node_id == ctx.endpoint.id() {
            return Err(ApiError::bad("node_id is our own"));
        }
        send(&ctx, job).await
    }

    /// The next request for Python, waiting up to `wait_ms`; `None` when none came.
    pub async fn inbox_next(
        &self,
        request: InboxNextRequest,
    ) -> Result<Option<InboxItemReply>, ApiError> {
        let item = self.inbox.next(request.wait()?).await;
        Ok(item.map(|item| InboxItemReply {
            id: item.id,
            node_id: item.node_id.to_string(),
            frame: BASE64.encode(&item.frame),
            path: item.path,
            via: item.rendezvous.map(|_| "pair"),
            rendezvous: item.rendezvous.map(|key| key.to_string()),
        }))
    }

    /// Hand Python's reply to the waiting stream. 409 for an unknown or expired id.
    pub fn inbox_reply(&self, request: InboxReplyRequest) -> Result<(), ApiError> {
        let (id, frame) = request.validate()?;
        self.inbox.reply(id, frame)
    }

    /// Replace the admitted set and hello gating; returns how many ids are admitted.
    pub fn admit(&self, request: AdmitRequest) -> Result<usize, ApiError> {
        let set = request.validate()?;
        let count = set.ids.len();
        self.admission.replace(set);
        Ok(count)
    }

    /// The live message links (empty before start).
    pub async fn links(&self) -> LinksReply {
        let links = self.msg_ctx().await.map(|ctx| ctx.conns.list());
        LinksReply {
            links: links.unwrap_or_default(),
        }
    }

    /// Close links idle for at least `max_idle`; returns how many. For tests.
    pub async fn close_idle_links(&self, max_idle: Duration) -> usize {
        self.msg_ctx()
            .await
            .map_or(0, |ctx| ctx.conns.close_idle(max_idle))
    }

    /// Stop accepting and close the endpoint (at most 2 s). Safe to call when not started.
    pub async fn shutdown(&self) {
        self.rendezvous.close_all().await;
        let taken = self.running.lock().await.take();
        self.relay_hub.close_all().await;
        let Some(run) = taken else {
            return;
        };
        run.accept_task.abort();
        run.sweep_task.abort();
        run.keep_task.abort();
        // A timeout just means we exit without the graceful close.
        let _ = tokio::time::timeout(CLOSE_TIMEOUT, run.endpoint.close()).await;
    }
}
