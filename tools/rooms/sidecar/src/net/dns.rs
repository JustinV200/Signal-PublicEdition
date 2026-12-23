//! The endpoint's DNS: iroh's own resolver, with the operating system's behind it.

use std::io;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};
use std::pin::Pin;

use iroh::dns::{BoxIter, DNS_TIMEOUT, DnsError, DnsResolver, Resolver, TxtRecordData};

/// A boxed future, the shape iroh's `Resolver` trait asks for.
type Boxed<T> = Pin<Box<dyn Future<Output = T> + Send>>;

/// Asks the operating system for a host's addresses (tests pass a fake).
type OsLookup = fn(String) -> Boxed<io::Result<Vec<IpAddr>>>;

/// iroh's resolver first; the OS's own lookup when that one fails.
///
/// iroh 1.7 (through simple-dns 0.13) reads an answer's EDNS status from the wrong byte, so it
/// rejects every good answer from a DNS server that rewrites all TTLs, as VMware's does. The OS
/// lookup goes through the user's own system DNS settings.
#[derive(Clone, Debug)]
struct OsFallback {
    first: DnsResolver,
    os: OsLookup,
}

/// The resolver for a real (`NetMode::N0`) endpoint.
pub fn resolver() -> DnsResolver {
    with_os_fallback(DnsResolver::new(), |host| {
        Box::pin(async move {
            Ok(tokio::net::lookup_host((host, 0))
                .await?
                .map(|a| a.ip())
                .collect())
        })
    })
}

fn with_os_fallback(first: DnsResolver, os: OsLookup) -> DnsResolver {
    DnsResolver::custom(OsFallback { first, os })
}

impl OsFallback {
    /// The OS's addresses for `host`, or `error` (iroh's own) when it has no answer either.
    /// "No such name" is an answer, so it isn't asked again. Neither is a timeout: DNS isn't
    /// answering, and each `getaddrinfo` would hold a thread that can't be cancelled.
    async fn ask_os(&self, host: String, error: DnsError) -> Result<Vec<IpAddr>, DnsError> {
        if matches!(error, DnsError::NxDomain { .. } | DnsError::Timeout { .. }) {
            return Err(error);
        }
        (self.os)(host).await.map_err(|_| error)
    }
}

/// The addresses of one family.
fn only<T: Send + 'static>(ips: Vec<IpAddr>, family: fn(IpAddr) -> Option<T>) -> BoxIter<T> {
    Box::new(ips.into_iter().filter_map(family))
}

impl Resolver for OsFallback {
    fn lookup_ipv4(&self, host: String) -> Boxed<Result<BoxIter<Ipv4Addr>, DnsError>> {
        let this = self.clone();
        Box::pin(async move {
            let found = match this.first.lookup_ipv4(host.clone(), DNS_TIMEOUT).await {
                Ok(ips) => ips.collect(),
                Err(error) => this.ask_os(host, error).await?,
            };
            Ok(only(found, |ip| match ip {
                IpAddr::V4(ip) => Some(ip),
                _ => None,
            }))
        })
    }

    fn lookup_ipv6(&self, host: String) -> Boxed<Result<BoxIter<Ipv6Addr>, DnsError>> {
        let this = self.clone();
        Box::pin(async move {
            let found = match this.first.lookup_ipv6(host.clone(), DNS_TIMEOUT).await {
                Ok(ips) => ips.collect(),
                Err(error) => this.ask_os(host, error).await?,
            };
            Ok(only(found, |ip| match ip {
                IpAddr::V6(ip) => Some(ip),
                _ => None,
            }))
        })
    }

    /// No fallback: the OS lookup has no TXT. iroh also finds a node by id over HTTPS (pkarr),
    /// which only needs addresses.
    fn lookup_txt(&self, host: String) -> Boxed<Result<BoxIter<TxtRecordData>, DnsError>> {
        let first = self.first.clone();
        Box::pin(async move {
            let found: Vec<_> = first.lookup_txt(host, DNS_TIMEOUT).await?.collect();
            Ok(Box::new(found.into_iter()) as BoxIter<_>)
        })
    }

    fn clear_cache(&self) {
        self.first.clear_cache();
    }

    fn reset(&self) -> Box<dyn Resolver> {
        self.first.reset();
        Box::new(self.clone())
    }
}

#[cfg(test)]
mod tests {
    use std::sync::atomic::{AtomicUsize, Ordering};

    use iroh::dns::NameserverConfig;

    use super::*;

    const SERVED: Ipv4Addr = Ipv4Addr::new(192, 0, 2, 1);

    /// Answers one query with SERVED, its EDNS record's "TTL" rewritten to 5.
    async fn ttl_rewriting_server() -> DnsResolver {
        let socket = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        let addr = socket.local_addr().unwrap();
        tokio::spawn(async move {
            let mut buf = [0u8; 512];
            let (len, from) = socket.recv_from(&mut buf).await.unwrap();
            // The question sits between the 12-byte header and the 11-byte EDNS record.
            let mut reply = buf[..len - 11].to_vec();
            reply[2..4].copy_from_slice(&[0x81, 0x80]);
            reply[7] = 1; // one answer
            reply.extend([0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 5, 0, 4]);
            reply.extend(SERVED.octets());
            reply.extend([0, 0, 41, 0x04, 0xd0, 0, 0, 0, 5, 0, 0]);
            socket.send_to(&reply, from).await.unwrap();
        });
        DnsResolver::with_nameserver(addr)
    }

    /// Failing here after an iroh update most likely means upstream reads the answer now
    /// (the result is SERVED): then this whole file can go.
    #[tokio::test]
    async fn a_ttl_rewriting_dns_server_falls_back_to_the_os() {
        let dns = with_os_fallback(ttl_rewriting_server().await, |_| {
            Box::pin(async {
                Ok(vec![
                    "2001:db8::7".parse().unwrap(),
                    "192.0.2.7".parse().unwrap(),
                ])
            })
        });
        let found: Vec<_> = dns
            .lookup_ipv4("relay.example.", DNS_TIMEOUT)
            .await
            .unwrap()
            .collect();
        assert_eq!(found, ["192.0.2.7".parse::<IpAddr>().unwrap()]);
    }

    /// A nameserver that answers every query with "no such name", or never answers. No public
    /// servers stand behind it.
    async fn refusing_server(says_no_such_name: bool) -> DnsResolver {
        let socket = tokio::net::UdpSocket::bind("127.0.0.1:0").await.unwrap();
        let addr = socket.local_addr().unwrap();
        tokio::spawn(async move {
            let mut buf = [0u8; 512];
            loop {
                let (len, from) = socket.recv_from(&mut buf).await.unwrap();
                if says_no_such_name {
                    buf[2..4].copy_from_slice(&[0x81, 0x83]);
                    socket.send_to(&buf[..len], from).await.unwrap();
                }
            }
        });
        DnsResolver::builder()
            .add_nameserver_config(NameserverConfig::udp(addr.ip()).with_port(addr.port()))
            .disable_fallback()
            .build()
    }

    #[tokio::test]
    async fn no_answer_and_no_such_name_never_reach_the_os() {
        static ASKED: AtomicUsize = AtomicUsize::new(0);
        for says_no_such_name in [true, false] {
            let fallback = OsFallback {
                first: refusing_server(says_no_such_name).await,
                os: |_| {
                    ASKED.fetch_add(1, Ordering::SeqCst);
                    Box::pin(async { Ok(vec![IpAddr::V4(SERVED)]) })
                },
            };
            // The trait method, so no outer timeout can hide a call to the OS.
            let found = fallback.lookup_ipv4("relay.example.".into()).await;
            assert!(found.is_err());
        }
        assert_eq!(ASKED.load(Ordering::SeqCst), 0);
    }
}
