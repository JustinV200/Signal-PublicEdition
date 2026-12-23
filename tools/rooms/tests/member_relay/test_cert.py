"""The relay cert is made once, kept with its key sealed, and never silently replaced."""

import pytest

from signal_rooms.member_relay import MemberRelayError, load_or_create_cert


def test_made_once_and_the_key_is_sealed(tmp_path):
    first = load_or_create_cert(tmp_path)
    assert load_or_create_cert(tmp_path) == first
    stored = (tmp_path / "member_relay_cert.json").read_bytes()
    assert first.key_der not in stored
    assert "key_der" not in repr(first)


def test_a_damaged_file_raises_and_stays(tmp_path):
    path = tmp_path / "member_relay_cert.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(MemberRelayError):
        load_or_create_cert(tmp_path)
    assert path.read_text(encoding="utf-8") == "{}"
