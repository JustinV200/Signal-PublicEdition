"""Tests for phone_link_lines: no phone link is offered that the server would refuse."""

import pytest

from audiohub.config import PhoneSettings
from audiohub.phone import phone_link_lines


@pytest.mark.parametrize("allowed_hosts", [("pc.tail1234.ts.net",), ()], ids=["hosts", "neither"])
def test_without_an_owner_login_it_says_to_set_one_instead_of_the_phone_link(allowed_hosts):
    settings = PhoneSettings(allowed_hosts=allowed_hosts)
    lines = phone_link_lines(settings, "secret")
    assert "owner_login" in lines[1]
    assert allowed_hosts or "allowed_hosts" in lines[1]
    assert not any("https://" in line for line in lines)
