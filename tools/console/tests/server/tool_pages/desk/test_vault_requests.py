"""The Vault page's request bodies: a secret key is refused, origins and fields are checked."""

import pytest

from signal_console.server.tool_pages.desk.vault.origins import canonical_origin
from signal_console.server.tool_pages.desk.vault.requests import (
    NEVER_SENT_WORDS,
    check_id_body,
    check_login_body,
)

ADD = {"name": "Canvas", "id": "canvas", "origins": ["https://canvas.test"], "confirm": "always"}


@pytest.mark.parametrize(
    "key",
    [
        "password", "Password", "pass", "passwd", "pwd", "secret", "username", "user", "login",
        "token", "otp", "totp", "pin", "api_key", "new_password", "credentials",
    ],
)  # fmt: skip
def test_bodies_with_a_secret_key_are_refused(key):
    for check, body in ((check_login_body, ADD), (check_id_body, {"id": "github"})):
        with pytest.raises(ValueError) as raised:
            check({**body, key: "x"})
        assert str(raised.value) == NEVER_SENT_WORDS


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://github.com", "https://github.com"),
        ("https://GitHub.com/", "https://github.com"),
        ("https://x.test:8443", "https://x.test:8443"),
        ("https://x.test:443", "https://x.test"),
        (" https://a.com ", "https://a.com"),
        ("http://a.com", None),
        ("https://u@a.com", None),
        ("https://a.com/login", None),
        ("https://a.com?x=1", None),
        ("https://a.com#f", None),
        ("https://[::1]", None),
        ("https://bücher.de", None),
        ("https://-a.com", None),
        ("github.com", None),
        ("", None),
        ("https://a.com:99999", None),
        ("javascript:alert(1)", None),
    ],
)
def test_canonical_origin(text, expected):
    if expected is None:
        with pytest.raises(ValueError):
            canonical_origin(text)
    else:
        assert canonical_origin(text) == expected


@pytest.mark.parametrize(
    "change",
    [
        {"id": "Bad Id"},
        {"id": "github\n"},  # `$` would match before a final newline
        {"name": "  "},
        {"name": "bell\x07"},
        {"origins": []},
        {"origins": [f"https://a{i}.test" for i in range(11)]},
        {"origins": ["https://ok.test", 5]},
        {"confirm": "sometimes"},
        {"notes": "x"},
    ],
)
def test_login_fields_are_checked(change):
    with pytest.raises(ValueError):
        check_login_body({**ADD, **change})


def test_a_valid_login_body_is_trimmed_and_deduplicated():
    body = {
        **ADD,
        "name": " Canvas ",
        "origins": ["https://a.test", "https://A.test/", "https://b.test"],
    }

    fields = check_login_body(body)

    assert (fields.credential_id, fields.name, fields.confirm) == ("canvas", "Canvas", "always")
    assert fields.origins == ("https://a.test", "https://b.test")
    assert check_id_body({"id": "github"}) == "github"
    with pytest.raises(ValueError, match="id is missing"):
        check_id_body({})
