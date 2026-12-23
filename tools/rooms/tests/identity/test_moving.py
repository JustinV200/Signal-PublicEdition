"""Moving an identity: both keys and every sealed secret open on the other side, and only there."""

import base64
import io
import json
import os
import stat

import pytest

from signal_rooms.cli import main
from signal_rooms.cli.commands import _identity_move
from signal_rooms.daemon.main import EXIT_NO_IDENTITY, run_daemon
from signal_rooms.identity import (
    IdentityError,
    activate_identity,
    create_identity,
    drop_arriving,
    load_identity,
    moving,
    public_keys,
    receive_identity,
    send_identity,
)
from signal_rooms.log.recovery import NewRecovery
from signal_rooms.member_relay import load_or_create_cert
from signal_rooms.membership.recovery_file import seal_code, unseal_code
from signal_rooms.paths import STATE_DIR_ENV

ROOM = "ab" * 32
CODE = "CODE-WORDS-THAT-STAY-SECRET"
KEY = "cd" * 32


def _old_install(state_dir):
    """An identity, a sealed recovery code and a relay cert: (public keys, code file, cert)."""
    create_identity(state_dir)
    code_file = seal_code(state_dir, ROOM, NewRecovery(CODE, {"public_key": KEY}))
    cert = load_or_create_cert(state_dir)
    return public_keys(state_dir), code_file.relative_to(state_dir), cert


def _secrets(bundle):
    """Every secret a bundle holds, as base64, hex and (the code) plain text."""
    values = [bundle["identity"]["secret"], bundle["endpoint"]["secret"], bundle["relay"]["secret"]]
    values += [code["secret"] for code in bundle["codes"]]
    return [*values, *(base64.b64decode(v).hex() for v in values), CODE]


def _files(state_dir):
    return {p.relative_to(state_dir).as_posix(): p.read_bytes() for p in state_dir.rglob("*.json")}


def test_send_receive_activate_keeps_the_keys_and_opens_every_secret(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    keys, code_file, cert = _old_install(old)

    bundle = json.loads(json.dumps(send_identity(old)))
    receive_identity(new, bundle)
    receive_identity(new, bundle)  # a repeat replaces it
    assert list(_files(new)) == [moving.ARRIVING_FILE]
    activate_identity(new)
    activate_identity(new)  # nothing arriving, the identity is there: still fine

    assert public_keys(new) == keys
    assert load_identity(new).identity_public_key == keys[0]
    assert unseal_code(new / code_file) == CODE
    assert load_or_create_cert(new) == cert
    assert not (new / moving.ARRIVING_FILE).exists()
    on_disk = b"".join(_files(new).values()).decode()
    assert not any(secret in on_disk for secret in _secrets(bundle))
    if os.name != "nt":  # Windows' owner-only is an ACL, not a mode
        written = (new / "identity.json", new / code_file, new / "member_relay_cert.json")
        assert {stat.S_IMODE(path.stat().st_mode) for path in written} == {0o600}


def test_a_stray_file_among_the_codes_stops_send_by_name(tmp_path):
    _, code_file, _ = _old_install(tmp_path)
    stray = tmp_path / code_file.parent / f"{KEY[:16]} - Copy.json"
    stray.write_bytes((tmp_path / code_file).read_bytes())

    with pytest.raises(IdentityError, match="Copy.json"):
        send_identity(tmp_path)


@pytest.mark.parametrize(
    "damaged",
    ["identity.json", f"rooms/{ROOM}/recovery-codes/{KEY[:16]}.json", "member_relay_cert.json"],
)
def test_a_file_that_will_not_open_stops_send_by_name(tmp_path, damaged):
    _old_install(tmp_path)
    good = send_identity(tmp_path)
    path = tmp_path / damaged
    data = json.loads(path.read_text(encoding="utf-8"))
    record = data.get("identity", data)
    field = "blob" if "blob" in record else "secret_blob"
    record[field] = base64.b64encode(b"\x01" * 80).decode()
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(IdentityError) as error:
        send_identity(tmp_path)

    assert path.name in str(error.value)
    assert not any(secret in str(error.value) for secret in _secrets(good))


def test_a_crash_between_any_two_writes_is_finished_by_a_rerun(tmp_path, monkeypatch):
    keys, code_file, cert = _old_install(tmp_path / "old")
    bundle = send_identity(tmp_path / "old")
    real_write = moving._write_durably

    for crash_after in range(4):  # before each of code, relay, identity.json and the delete
        new = tmp_path / f"new{crash_after}"
        receive_identity(new, bundle)
        done = []

        def write_then_die(path, data, done=done, limit=crash_after):
            if len(done) == limit:
                raise RuntimeError("power cut")
            real_write(path, data)
            done.append(path)

        with monkeypatch.context() as patch:
            patch.setattr(moving, "_write_durably", write_then_die)
            if crash_after == 3:  # all written, the arriving file not yet deleted
                patch.setattr(moving.Path, "unlink", _die)
            with pytest.raises(RuntimeError):
                activate_identity(new)
        # identity.json is written last, so a half-done install has none.
        assert (new / "identity.json").exists() == (crash_after == 3)

        activate_identity(new)

        assert public_keys(new) == keys
        assert unseal_code(new / code_file) == CODE and load_or_create_cert(new) == cert
        assert not (new / moving.ARRIVING_FILE).exists()


def _die(*_args, **_kwargs):
    raise RuntimeError("power cut")


@pytest.mark.parametrize("same_key", [True, False])
def test_activate_tidies_an_identity_moved_earlier(tmp_path, same_key):
    old, new = tmp_path / "old", tmp_path / "new"
    create_identity(old)
    bundle = send_identity(old)
    new.mkdir()
    earlier = old if same_key else tmp_path / "other"
    if not same_key:
        create_identity(earlier)
    moved = (earlier / "identity.json").read_bytes()
    (new / moving.MOVED_FILE).write_bytes(moved)
    earlier_key = public_keys(earlier)[0]

    receive_identity(new, bundle)
    activate_identity(new)

    assert not (new / moving.MOVED_FILE).exists()
    kept = new / f"identity.moved-{earlier_key[:8]}.json"
    assert (None if same_key else moved) == (kept.read_bytes() if kept.exists() else None)


def test_a_second_unreadable_moved_identity_keeps_the_first(tmp_path):
    create_identity(tmp_path)
    for content in ("first", "second"):
        (tmp_path / moving.MOVED_FILE).write_text(content, encoding="utf-8")
        activate_identity(tmp_path)

    kept = sorted(tmp_path.glob("identity.moved*"))
    assert sorted(path.read_text(encoding="utf-8") for path in kept) == ["first", "second"]


@pytest.mark.parametrize("name", [moving.ARRIVING_FILE, moving.MOVED_FILE])
def test_no_identity_is_made_while_one_is_on_the_move(state, capsys, name):
    state.mkdir()
    (state / name).write_text("{}", encoding="utf-8")

    assert main(["identity", "init", "--name", "A"]) == 1
    refused = capsys.readouterr().err
    with pytest.raises(IdentityError) as error:
        load_identity(state)

    assert "fleet status" in refused and "fleet status" in str(error.value)
    assert "identity init" not in refused + str(error.value)
    assert not (state / "identity.json").exists()


def _fleet_file(repo, name, content):
    """Write (or, for None, remove) one of fleet's state files in a made-up checkout."""
    path = repo / _identity_move.FLEET_STATE / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    if content is not None:
        path.write_text(content, encoding="utf-8")


def test_send_and_activate_wait_for_fleets_state(state, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(_identity_move, "REPO_ROOT", tmp_path)
    create_identity(state)
    for away in (None, "{half", "[]", '{"state":"moved"}', '{"state":"arriving"}'):
        _fleet_file(tmp_path, "away.json", away)
        monkeypatch.setattr("sys.stdin", io.StringIO('{"v":1,"for":"fleet"}\n'))
        assert main(["identity", "send"]) == 1, away
        assert capsys.readouterr().out == ""
    (state / moving.ARRIVING_FILE).write_text("{}", encoding="utf-8")
    for arrival in (
        None,
        "{half",
        '{"phase":"receiving"}',
        '{"phase":"ready"}',
        '{"phase":"done"}',
    ):
        _fleet_file(tmp_path, "arrival.json", arrival)
        assert main(["identity", "activate"]) == 1, arrival

    # Nothing arriving: it only tidies the active identity, so it needs no arrival.json.
    (state / moving.ARRIVING_FILE).unlink()
    _fleet_file(tmp_path, "arrival.json", None)
    (state / moving.MOVED_FILE).write_bytes((state / "identity.json").read_bytes())
    assert main(["identity", "activate"]) == 0
    assert not (state / moving.MOVED_FILE).exists()


def test_a_moved_identity_neither_loads_nor_starts_the_daemon(tmp_path):
    create_identity(tmp_path)
    (tmp_path / "identity.json").rename(tmp_path / moving.MOVED_FILE)

    with pytest.raises(IdentityError):
        load_identity(tmp_path)
    assert run_daemon(tmp_path) == EXIT_NO_IDENTITY


def test_receive_and_activate_refuse_what_they_should(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    _old_install(old)
    bundle = send_identity(old)
    swapped = {**bundle, "identity": {**bundle["identity"], "secret": bundle["endpoint"]["secret"]}}
    escaping = {**bundle, "codes": [{**bundle["codes"][0], "file": "../../identity.json"}]}

    for bad in (swapped, escaping, {**bundle, "v": 2}, {"v": 1}, []):
        with pytest.raises(IdentityError) as error:
            receive_identity(new, bad)
        assert not any(secret in str(error.value) for secret in _secrets(bundle))
    assert not new.exists()
    with pytest.raises(IdentityError):
        activate_identity(new)
    with pytest.raises(IdentityError):
        receive_identity(old, bundle)  # an identity is already there

    receive_identity(new, bundle)
    create_identity(new)  # another key became active meanwhile
    before = _files(new)
    with pytest.raises(IdentityError):
        activate_identity(new)
    assert _files(new) == before

    drop_arriving(new)
    drop_arriving(new)
    assert set(before) - set(_files(new)) == {moving.ARRIVING_FILE}


class _Terminal(io.StringIO):
    def isatty(self):
        return True


def test_the_commands_pipe_keys_across_and_print_no_secret_otherwise(
    tmp_path, monkeypatch, capsys, caplog
):
    old, new = tmp_path / "old", tmp_path / "new"
    keys, _, _ = _old_install(old)
    request = '{"v":1,"for":"fleet"}\n'
    monkeypatch.setattr(_identity_move, "REPO_ROOT", tmp_path)
    _fleet_file(tmp_path, "away.json", '{"v":1,"state":"moving","other":"newpc"}')
    _fleet_file(tmp_path, "arrival.json", '{"phase":"released"}')

    def run(command, state_dir, stdin):
        monkeypatch.setenv(STATE_DIR_ENV, str(state_dir))
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        code = main(["identity", command])
        return code, capsys.readouterr()

    code, sent = run("send", old, request)
    assert code == 0
    secrets = _secrets(json.loads(sent.out))

    assert run("send", old, "please\n")[0] == 1
    with monkeypatch.context() as patch:
        terminal = _Terminal()
        patch.setattr("sys.stdout", terminal)
        patch.setattr("sys.stdin", io.StringIO(request))
        assert main(["identity", "send"]) == 1
        assert terminal.getvalue() == ""
    capsys.readouterr()

    said = []
    for command, stdin in (
        ("receive", sent.out[:-40]),  # cut off half way
        ("receive", sent.out),
        ("activate", ""),
        ("receive", sent.out),  # refused: an identity is here now
        ("drop", ""),
    ):
        said.append(run(command, new, stdin))
    assert [code for code, _ in said] == [1, 0, 0, 1, 0]
    assert public_keys(new) == keys
    text = "".join(out.out + out.err for _, out in said) + caplog.text
    assert not any(secret in text for secret in secrets)
