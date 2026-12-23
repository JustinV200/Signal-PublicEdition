//! The message transport: opaque frames over ALPN `signal/rooms/msg/0`, one bi
//! stream per request with the reply on the same stream. The sidecar never
//! parses a frame; Python validates. See the sidecar README for the contract.

pub mod admit;
pub mod conns;
pub mod inbox;
pub mod send;
pub mod serve;

use std::sync::Arc;

use iroh::Endpoint;

use admit::Admission;
use conns::Conns;
use inbox::Inbox;

/// ALPN of the message transport, version 0.
pub const MSG_ALPN: &[u8] = b"signal/rooms/msg/0";

/// Close/reset code: the link sat idle too long.
pub const CODE_IDLE: u32 = 10;
/// Close/reset code: a frame was over the size limit.
pub const CODE_TOO_LARGE: u32 = 11;
/// Close/reset code: the inbox or the link table is full.
pub const CODE_BUSY: u32 = 12;
/// Reset code: Python gave no reply in time.
pub const CODE_NO_REPLY: u32 = 13;
/// Close/reset code: the sender isn't admitted.
pub const CODE_NOT_ADMITTED: u32 = 14;

/// Plain words for a close or reset code, as shown in a failed `/v1/send`.
pub fn code_words(code: u64) -> &'static str {
    match code {
        c if c == u64::from(CODE_IDLE) => "link closed while idle",
        c if c == u64::from(CODE_TOO_LARGE) => "peer refused: frame too large",
        c if c == u64::from(CODE_BUSY) => "peer is busy: inbox full",
        c if c == u64::from(CODE_NO_REPLY) => "peer gave no reply in time",
        c if c == u64::from(CODE_NOT_ADMITTED) => "peer refused: not admitted",
        _ => "peer closed the link",
    }
}

/// Everything the message code shares; cheap to clone.
#[derive(Clone)]
pub struct MsgCtx {
    /// Our endpoint, for dialing.
    pub endpoint: Endpoint,
    /// Live links.
    pub conns: Arc<Conns>,
    /// Requests waiting for Python.
    pub inbox: Arc<Inbox>,
    /// Who may talk to us.
    pub admission: Arc<Admission>,
}
