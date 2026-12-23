"""`vault import`: piped job-site logins, added once, never quoted anywhere."""

import io
import json

import pytest

from vault.cli.lock import dialog_lock
from vault.cli.main import EXIT_USER_ERROR, main
from vault.store import load_vault

PASSWORDS = ("Pa55-first!", "Pa55-zweite-\u00e9!")
LOGINS = [
    {"site": "acme.example.test", "username": "me@example.test", "password": PASSWORDS[0]},
    {"site": "Jobs.Example.test", "username": "me@example.test", "password": PASSWORDS[1]},
]


def _import(cli, logins):
    return main(["import"], cli.context(stdin=io.StringIO(json.dumps({"v": 1, "logins": logins}))))


def test_import_adds_usable_logins_once(cli, capsys, caplog):
    assert _import(cli, LOGINS) == 0
    assert _import(cli, LOGINS) == 0

    assert [json.loads(line) for line in cli.output] == [
        {"added": 2, "skipped": 0},
        {"added": 0, "skipped": 2},
    ]
    # What a fill reads: the exact origin, the sealed login, and it asks first.
    meta = load_vault(cli.store_path).find("job-jobs-example-test").meta
    assert meta.origins == ("https://jobs.example.test",)
    assert meta.name == "Job site: jobs.example.test"
    assert meta.policy == {"confirm": "always"}
    assert cli.open_login("job-jobs-example-test") == ("me@example.test", PASSWORDS[1])
    audit = cli.audit_path.read_text(encoding="utf-8")
    assert audit.count('"add"') == 2
    seen = audit + "".join(cli.output) + "".join(capsys.readouterr()) + caplog.text
    seen += cli.store_path.read_text(encoding="utf-8")
    assert not any(password in seen for password in PASSWORDS)


def test_a_held_lock_stops_import(cli, capsys):
    before = cli.store_path.read_bytes()

    with dialog_lock(cli.lock_path):
        assert _import(cli, LOGINS) == EXIT_USER_ERROR

    assert "another vault window or command is open" in capsys.readouterr().err
    assert cli.store_path.read_bytes() == before


def test_an_id_taken_by_another_login_gets_a_number(cli):
    long_site = f"{'a' * 40}.{'b' * 40}.example.test"
    first = {"site": long_site, "username": "u", "password": "p1"}
    # Another origin whose cut id is the same, then another username on the first origin.
    second = {**first, "site": long_site.replace("example", "another"), "password": "p2"}
    third = {**first, "username": "other", "password": "p3"}

    assert _import(cli, [first, second, third]) == 0
    assert _import(cli, [third, second, first]) == 0

    ids = [r.meta.id for r in load_vault(cli.store_path).records if r.meta.id.startswith("job-")]
    assert len(set(ids)) == 3 and all(len(i) <= 64 for i in ids)
    assert ids[1].endswith("-2") and ids[2].endswith("-3")
    assert cli.open_login(ids[2]) == ("other", "p3")
    assert json.loads(cli.output[-1]) == {"added": 0, "skipped": 3}


@pytest.mark.parametrize(
    "text",
    [
        f'{{"v":1,"logins":[{{"site":"a.test","password":"{PASSWORDS[0]}"}}]}}',
        f'{{"v":1,"logins":[{{"site":"{PASSWORDS[0]}","username":"u","password":"p"}}]}}',
        f'{{"v":2,"logins":[],"x":"{PASSWORDS[0]}"}}',
        f'{{"v":1,"logins":["{PASSWORDS[0]}"]}}',
        f"{PASSWORDS[0]} not json",
    ],
)
def test_bad_input_adds_nothing_and_is_not_quoted(cli, capsys, text):
    before = cli.store_path.read_bytes()

    assert main(["import"], cli.context(stdin=io.StringIO(text))) == EXIT_USER_ERROR

    assert PASSWORDS[0] not in "".join(capsys.readouterr())
    assert cli.store_path.read_bytes() == before


def test_import_refuses_a_terminal_and_a_missing_vault(cli, capsys):
    assert main(["import"], cli.context()) == EXIT_USER_ERROR  # the harness's stdin is a terminal
    assert "pipe" in capsys.readouterr().err

    cli.store_path.unlink()
    assert _import(cli, LOGINS) == EXIT_USER_ERROR
    assert "run `vault init`" in capsys.readouterr().err
    assert not cli.store_path.exists()
