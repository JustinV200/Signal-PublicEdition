"""The sealed account store: passwords only sealed, and nothing overwritten when it can't open."""

import json
import os
import stat
import sys

import pytest

from jobhunt_tool import accounts
from jobhunt_tool.accounts import key, password
from jobhunt_tool.errors import Refused
from jobhunt_tool.settings import ConfigError

sealing = pytest.mark.skipif(sys.platform == "win32", reason="Linux sealing")
HOST = "acme.wd5.myworkdayjobs.com"
OTHER = "beta.example.com"


def line(*args, **kwargs) -> dict:
    return json.loads(accounts.account_line(*args, **kwargs))


def test_every_password_has_all_four_character_sets():
    for _ in range(300):
        made = password.new_password()
        assert len(made) == password.LENGTH
        assert all(set(made) & set(chars) for chars in password.CHARACTER_SETS)


@sealing
def test_a_site_keeps_its_password_and_confirm_marks_it_created(account_paths):
    first = line(f" {HOST.upper()} ", email="a@b.test")
    again = line(HOST)
    confirmed = line(HOST, confirm=True)
    assert (first["site"], first["status"]) == (HOST, "pending")
    assert again["password"] == first["password"] == confirmed["password"]
    assert (confirmed["status"], confirmed["email"]) == ("created", "a@b.test")
    stored = json.loads((account_paths / "state" / "accounts.json").read_text())[HOST]
    assert set(stored) == {"email", "status", "password", "updated"}
    assert accounts.list_hosts() == [(HOST, "created")]


@sealing
def test_the_password_is_only_on_disk_sealed_and_the_files_are_private(account_paths):
    made = line(HOST)["password"]
    line(OTHER)
    for path in account_paths.rglob("*"):
        if path.is_file():
            assert made.encode() not in path.read_bytes()
    modes = {
        name: stat.S_IMODE(os.stat(account_paths / name).st_mode)
        for name in ("state", "state/accounts.json", f"share/{key.KEY_FILE_NAME}")
    }
    assert list(modes.values()) == [0o700, 0o600, 0o600]
    assert made not in str(accounts.list_hosts())


@sealing
@pytest.mark.parametrize("damage", ["key lost", "key changed", "entry moved", "store broken"])
def test_a_store_that_cannot_open_is_never_changed(account_paths, damage):
    made = line(HOST)["password"]
    store = account_paths / "state" / "accounts.json"
    key_path = account_paths / "share" / key.KEY_FILE_NAME
    if damage == "key lost":
        key_path.unlink()
    elif damage == "key changed":
        key_path.write_bytes(os.urandom(key.KEY_SIZE_BYTES))
    elif damage == "entry moved":
        store.write_text(json.dumps({OTHER: json.loads(store.read_text())[HOST]}))
    else:
        store.write_text("{not json")
    before = store.read_bytes()
    for site, confirm in [(HOST, False), (OTHER, False), ("new.example.com", False)]:
        if damage == "entry moved" and site == HOST:
            continue  # no entry under that host any more, and the next call covers it
        with pytest.raises(Refused, match="can't be opened") as caught:
            accounts.account_line(site, confirm)
        assert made not in str(caught.value)
    assert store.read_bytes() == before
    assert key_path.exists() == (damage != "key lost")


@pytest.mark.parametrize(
    ("site", "confirm", "words"),
    [
        ("https://acme.com/x", False, "not a host name"),
        ("acme", False, "not a host name"),
        ("-a.com", False, "not a host name"),
        (HOST, True, "get its password first"),
    ],
)
def test_bad_hosts_and_an_early_confirm_are_refused(account_paths, site, confirm, words):
    with pytest.raises(Refused, match=words):
        accounts.account_line(site, confirm)
    assert not (account_paths / "state" / "accounts.json").exists()


def test_with_no_email_given_or_configured_no_account_is_made(account_paths):
    (account_paths / "config.toml").unlink()

    with pytest.raises(ConfigError, match="account_email"):
        accounts.account_line(HOST)

    assert not (account_paths / "state" / "accounts.json").exists()
