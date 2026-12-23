"""This install's relay cert: made once, kept, because members pin its exact bytes.

Part of member_relay/. `<state_dir>/member_relay_cert.json` holds the cert and the key sealed by
the secret store. A damaged file is an error and is never replaced on its own.
"""

import base64
import datetime
import json
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from signal_rooms.member_relay.config import MemberRelayError
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.secrets import SecretStoreError, protect, unprotect

CERT_FILE = "member_relay_cert.json"
CERT_VERSION = 1
ENTROPY = b"signal-rooms member-relay-key v1"
NAME = "signal-member-relay"  # no user or PC name in the cert
VALID_DAYS = 3650


@dataclass(frozen=True)
class RelayCert:
    """The cert and its PKCS8 key, both DER; the key is left out of `repr`."""

    cert_der: bytes
    key_der: bytes = field(repr=False)


def load_or_create_cert(state_dir: Path) -> RelayCert:
    """The stored cert, or a new one on first use.

    Raises:
        MemberRelayError: the file is damaged or the key can't be sealed or opened.
    """
    path = state_dir / CERT_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["v"] != CERT_VERSION:
            raise ValueError("unknown version")
        cert_der = base64.b64decode(data["cert"], validate=True)
        key_der = unprotect(base64.b64decode(data["secret_blob"], validate=True), ENTROPY)
    except FileNotFoundError:
        return _create(path)
    except (OSError, ValueError, KeyError, TypeError, SecretStoreError) as error:
        raise MemberRelayError(f"can't read {CERT_FILE}: {error}") from None
    return RelayCert(cert_der, key_der)


def _create(path: Path) -> RelayCert:
    """A self-signed ECDSA P-256 cert, stored with its key sealed."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NAME)])
    start = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + datetime.timedelta(days=VALID_DAYS))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(NAME)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    made = RelayCert(
        cert.public_bytes(serialization.Encoding.DER),
        key.private_bytes(
            serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )
    try:
        data = {
            "v": CERT_VERSION,
            "cert": base64.b64encode(made.cert_der).decode("ascii"),
            "secret_blob": base64.b64encode(protect(made.key_der, ENTROPY)).decode("ascii"),
        }
        write_json_atomic(path, data)
    except (OSError, SecretStoreError) as error:
        raise MemberRelayError(f"can't store {CERT_FILE}: {error}") from None
    return made
