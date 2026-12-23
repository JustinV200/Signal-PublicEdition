"""OfferBook: offers are filed under the sender's proven key and only members' count."""

import base64

import pytest

from signal_rooms.member_relay import OfferBook
from signal_rooms.sync import PeerKind, Sender

ROOM, KEY, OTHER = "aa" * 32, "bb" * 32, "cc" * 32
OFFER = {"url": "https://93.184.216.34:7843", "cert": base64.b64encode(b"c").decode()}
SENDER = Sender("node", KEY, PeerKind.MEMBER, None, ROOM)


def test_filed_under_the_sender_and_kept_across_a_restart(tmp_path):
    book = OfferBook(tmp_path, allow_loopback=False)
    with pytest.raises(ValueError):
        book.handle({"offer": OFFER, "key": OTHER}, SENDER)
    book.handle({"offer": OFFER}, SENDER)
    assert list(book.current(ROOM, {KEY, OTHER})) == [KEY]
    assert book.current(ROOM, {OTHER}) == {}  # no longer a member
    book.save_if_dirty()
    again = OfferBook(tmp_path, allow_loopback=False)
    assert again.current(ROOM, {KEY})[KEY].url == OFFER["url"]
    again.handle({"offer": None}, SENDER)
    assert again.current(ROOM, {KEY}) == {}
