//! Serving requests that arrive on a message link: read the frame, queue it
//! for Python, wait for the reply and write it back on the same stream.
//! Both inbound and outbound links are served, so either side can request.

use iroh::endpoint::{Connection, ReadToEndError, RecvStream, SendStream, VarInt};

use tokio::sync::oneshot;

use super::inbox::{Inbox, PushError, REPLY_TTL};
use super::{CODE_BUSY, CODE_NO_REPLY, CODE_NOT_ADMITTED, CODE_TOO_LARGE, MsgCtx};
use crate::api_msg::MAX_FRAME_BYTES;
use crate::net::link_info::selected_path_and_rtt;

/// Track `conn` and start serving it. When the link table is full the link is
/// closed (busy) and this returns false.
pub fn adopt(ctx: &MsgCtx, conn: Connection, dir: &'static str) -> bool {
    if !ctx.conns.insert(conn.clone(), dir) {
        conn.close(CODE_BUSY.into(), b"busy");
        return false;
    }
    tokio::spawn(serve_link(ctx.clone(), conn));
    true
}

/// An inbound link: only admitted nodes get one; anyone else is closed and
/// nothing is recorded.
pub fn adopt_inbound(ctx: MsgCtx, conn: Connection) {
    if !ctx.admission.is_admitted(&conn.remote_id()) {
        conn.close(CODE_NOT_ADMITTED.into(), b"not admitted");
        return;
    }
    adopt(&ctx, conn, "in");
}

/// Accept request streams until the link ends, then forget the link.
async fn serve_link(ctx: MsgCtx, conn: Connection) {
    while let Ok((send, recv)) = conn.accept_bi().await {
        ctx.conns.touch(conn.stable_id());
        tokio::spawn(handle_stream(ctx.clone(), conn.clone(), send, recv));
    }
    ctx.conns.remove(conn.stable_id());
}

/// One request: check, read, queue, wait for Python, answer.
async fn handle_stream(ctx: MsgCtx, conn: Connection, mut send: SendStream, mut recv: RecvStream) {
    // Per stream, so it also covers links we dialed ourselves.
    if !ctx.admission.is_admitted(&conn.remote_id()) {
        let code = VarInt::from_u32(CODE_NOT_ADMITTED);
        let _ = recv.stop(code);
        let _ = send.reset(code);
        return;
    }
    let frame = match recv.read_to_end(MAX_FRAME_BYTES).await {
        Ok(frame) if !frame.is_empty() => frame,
        Err(ReadToEndError::TooLong) => {
            // A peer that overshoots the limit gets the whole link closed.
            return conn.close(CODE_TOO_LARGE.into(), b"frame too large");
        }
        Ok(_) => return reset(&mut send, CODE_TOO_LARGE),
        Err(_) => return,
    };
    let path = selected_path_and_rtt(&conn).map_or("relay", |p| p.0);
    let (id, reply) = match ctx.inbox.push(conn.remote_id(), frame, path) {
        Ok(pushed) => pushed,
        Err(PushError::Full | PushError::PeerBusy) => return reset(&mut send, CODE_BUSY),
    };
    write_python_reply(&ctx.inbox, id, reply, &mut send).await;
    ctx.conns.touch(conn.stable_id());
}

/// Wait for Python's reply to inbox item `id` and write it on `send`; on
/// silence reset the stream. Then forget the item. Shared with the rendezvous.
pub(crate) async fn write_python_reply(
    inbox: &Inbox,
    id: u64,
    reply: oneshot::Receiver<Vec<u8>>,
    send: &mut SendStream,
) {
    match tokio::time::timeout(REPLY_TTL, reply).await {
        Ok(Ok(bytes)) => {
            if send.write_all(&bytes).await.is_ok() {
                let _ = send.finish();
            }
        }
        _ => reset(send, CODE_NO_REPLY),
    }
    inbox.forget(id);
}

/// Reset a stream with one of the close codes.
pub(crate) fn reset(send: &mut SendStream, code: u32) {
    let _ = send.reset(VarInt::from_u32(code));
}
