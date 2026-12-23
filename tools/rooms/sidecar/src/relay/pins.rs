//! Pinned member-relay certs: exact cert bytes per IP address. Everything else
//! is checked against the built-in webpki roots, as iroh does by default.

use std::collections::{HashMap, HashSet};
use std::net::IpAddr;
use std::sync::{Arc, RwLock};

use iroh::tls::CaTlsConfig;
use rustls::client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier};
use rustls::crypto::{CryptoProvider, verify_tls12_signature, verify_tls13_signature};
use rustls::pki_types::{CertificateDer, ServerName, UnixTime};
use rustls::{DigitallySignedStruct, SignatureScheme};

/// The current pin set, shared with every TLS handshake of the main endpoint.
#[derive(Clone, Debug, Default)]
pub struct Pins(Arc<RwLock<HashMap<IpAddr, HashSet<Vec<u8>>>>>);

impl Pins {
    /// Swap in a new set (the full list every time, not a delta).
    pub fn replace(&self, pins: HashMap<IpAddr, HashSet<Vec<u8>>>) {
        // A poisoned lock still holds a whole map.
        *self.0.write().unwrap_or_else(|e| e.into_inner()) = pins;
    }

    /// True only for an IP server name whose pins hold exactly these cert bytes.
    /// A DNS name is never trusted by a pin.
    fn trusts(&self, name: &ServerName<'_>, cert: &[u8]) -> bool {
        let ServerName::IpAddress(ip) = name else {
            return false;
        };
        let pins = self.0.read().unwrap_or_else(|e| e.into_inner());
        pins.get(&IpAddr::from(*ip))
            .is_some_and(|certs| certs.contains(cert))
    }
}

/// Accepts a pinned cert as it is; otherwise defers to the webpki verifier.
#[derive(Debug)]
struct PinnedVerifier {
    pins: Pins,
    fallback: Arc<dyn ServerCertVerifier>,
    provider: Arc<CryptoProvider>,
}

impl ServerCertVerifier for PinnedVerifier {
    fn verify_server_cert(
        &self,
        end_entity: &CertificateDer<'_>,
        intermediates: &[CertificateDer<'_>],
        server_name: &ServerName<'_>,
        ocsp: &[u8],
        now: UnixTime,
    ) -> Result<ServerCertVerified, rustls::Error> {
        if self.pins.trusts(server_name, end_entity) {
            return Ok(ServerCertVerified::assertion());
        }
        self.fallback
            .verify_server_cert(end_entity, intermediates, server_name, ocsp, now)
    }

    // Both signature checks must really verify: a cert is public, and only this
    // proves the server holds its key.
    fn verify_tls12_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, rustls::Error> {
        verify_tls12_signature(
            message,
            cert,
            dss,
            &self.provider.signature_verification_algorithms,
        )
    }

    fn verify_tls13_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, rustls::Error> {
        verify_tls13_signature(
            message,
            cert,
            dss,
            &self.provider.signature_verification_algorithms,
        )
    }

    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.provider
            .signature_verification_algorithms
            .supported_schemes()
    }
}

/// The TLS trust for an endpoint that may use member relays: the pins, then webpki.
pub fn ca_tls(pins: &Pins) -> CaTlsConfig {
    let pins = pins.clone();
    CaTlsConfig::custom_server_cert_verifier(Arc::new(move |provider: Arc<CryptoProvider>| {
        let fallback = CaTlsConfig::embedded().server_cert_verifier(provider.clone())?;
        let verifier: Arc<dyn ServerCertVerifier> = Arc::new(PinnedVerifier {
            pins: pins.clone(),
            fallback,
            provider,
        });
        Ok(verifier)
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_pinned_cert_on_its_own_ip_is_trusted() {
        let pins = Pins::default();
        let ip: IpAddr = "192.0.2.7".parse().unwrap();
        pins.replace(HashMap::from([(ip, HashSet::from([vec![1, 2, 3]]))]));
        let name = |text: &'static str| ServerName::try_from(text).unwrap();
        assert!(pins.trusts(&name("192.0.2.7"), &[1, 2, 3]));
        assert!(!pins.trusts(&name("192.0.2.8"), &[1, 2, 3]));
        assert!(!pins.trusts(&name("relay.example"), &[1, 2, 3]));
        assert!(!pins.trusts(&name("192.0.2.7"), &[1, 2, 4]));
    }
}
