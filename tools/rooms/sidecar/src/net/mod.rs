//! Everything that touches iroh: endpoint setup, the accept loop, the hello
//! exchange, the message transport (`msg/`), link facts (kx, path, rtt) and the
//! record of peers that greeted us, and the rendezvous endpoints used for pairing.

pub mod accept;
pub mod dns;
pub mod endpoint;
pub mod hello;
pub mod link_info;
pub mod msg;
pub mod peers;
pub mod rendezvous;
