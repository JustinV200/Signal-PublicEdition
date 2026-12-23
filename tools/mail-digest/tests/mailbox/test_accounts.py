"""mail_digest.mailbox.accounts: the configured aliases, else every known one."""

import pytest

from mail_digest.mailbox import load_aliases

KNOWN = ("school", "personal", "school")
FALLBACK = ("personal", "school")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('[accounts]\naliases = ["work", "alt"]\n', ("work", "alt")),
        (None, FALLBACK),
        ("[models]\n", FALLBACK),
        ("[accounts]\naliases = []\n", FALLBACK),
        ('[accounts]\naliases = ["No Spaces"]\n', FALLBACK),
        ("accounts = [", FALLBACK),
    ],
    ids=["set", "no-file", "no-key", "empty", "bad-alias", "bad-toml"],
)
def test_aliases(tmp_path, text, expected):
    path = tmp_path / "mail-digest.toml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert load_aliases(KNOWN, path) == expected
