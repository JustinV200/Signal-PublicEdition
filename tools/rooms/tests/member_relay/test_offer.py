"""parse_offer: another member's url and cert are checked strictly."""

import base64

import pytest

from signal_rooms.member_relay import MemberRelayError, parse_offer

CERT = base64.b64encode(b"cert").decode()


@pytest.mark.parametrize("url", ["https://93.184.216.34:7843", "https://192.168.1.9:7843"])
def test_public_and_lan_addresses_pass(url):
    offer = parse_offer({"url": url, "cert": CERT}, allow_loopback=False)
    assert (offer.url, offer.cert) == (url, b"cert")
    assert parse_offer(offer.to_json(), allow_loopback=False) == offer


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://relay.example:7843"},
        {"url": "http://93.184.216.34:7843"},
        {"url": "https://user@93.184.216.34:7843"},
        {"url": "https://93.184.216.34:7843/relay"},
        {"url": "https://93.184.216.34"},
        {"url": "https://93.184.216.34:99999"},
        {"url": "https://[2001:4860::1]:7843"},
        {"url": "https://127.0.0.1:7843"},
        {"url": "https://0.0.0.0:7843"},
        {"url": "https://224.0.0.1:7843"},
        {"url": "https://169.254.1.1:7843"},
        {"cert": "not base64!"},
        {"cert": base64.b64encode(bytes(1537)).decode()},
        {"extra": 1},
    ],
)
def test_anything_else_is_refused(change):
    offer = {"url": "https://93.184.216.34:7843", "cert": CERT, **change}
    with pytest.raises(MemberRelayError):
        parse_offer(offer, allow_loopback=False)


def test_loopback_only_for_proofs():
    offer = {"url": "https://127.0.0.1:7843", "cert": CERT}
    assert parse_offer(offer, allow_loopback=True).url == offer["url"]
