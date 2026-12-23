"""The Vault provider: no secret leaves it, errors read plainly, fills are counted and worded."""

import json
from datetime import UTC, timedelta

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk.vault import PROVIDER, provider

LIST = ("vault", "list")
LIST_STDOUT = "github\tGitHub\thttps://github.com\talice@example.com\n"
# Every one of these is planted somewhere the provider reads past; none may come back out.
SECRETS = (
    "alice@example.com",
    "hunter2",
    "Tm9uY2VCYXNlNjQ=",
    "Q2lwaGVyVGV4dA==",
    "wrapped_dek",
    "challenge",
    "username_hint",
    "token=abc",
)


def _store(*records, provider_name="hello"):
    return {
        "version": 1,
        "provider": provider_name,
        "challenge": "Q2hhbGxlbmdlQjY0",
        "unlock_params": {},
        "wrapped_dek": {"nonce": "Tm9uY2VCYXNlNjQ=", "ciphertext": "Q2lwaGVyVGV4dA=="},
        "credentials": list(records),
    }


def _record(login_id, name, origin, confirm="always"):
    return {
        "id": login_id,
        "name": name,
        "origins": [origin],
        "username_hint": "alice@example.com",
        "policy": {"confirm": confirm},
        "version": 1,
        "nonce": "Tm9uY2VCYXNlNjQ=",
        "ciphertext": "Q2lwaGVyVGV4dA==",
    }


STORE = _store(
    _record("github", "GitHub", "https://github.com", "never"),
    _record("alpaca", "Alpaca", "https://app.alpaca.markets"),
)


@pytest.fixture
def cli(monkeypatch, tmp_path):
    PROVIDER._seen_until = None  # each test starts from a first read
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "local"))  # what Linux reads
    return FakeCli(monkeypatch, provider)


@pytest.fixture
def vault_dir(tmp_path):
    folder = tmp_path / "local" / "signal-vault"
    folder.mkdir(parents=True)
    (folder / "store.json").write_text(json.dumps(STORE), encoding="utf-8")
    return folder


def _audit(vault_dir, ctx, minutes_ago, event, login_id="", result="filled", **extra):
    at = (ctx.now() - timedelta(minutes=minutes_ago)).astimezone(UTC).isoformat(timespec="seconds")
    line = {"ts": at, "event": event, "credential_id": login_id, "result": result, **extra}
    with (vault_dir / "audit.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line) + "\n")


def _fill(vault_dir, ctx, minutes_ago, login_id, result="filled", **extra):
    top = {"top_origin": "https://github.com", **extra}
    _audit(vault_dir, ctx, minutes_ago, "fill", login_id, result, **top)


async def test_no_secret_field_leaves_the_provider(cli, ctx, vault_dir, tmp_path):
    cli.answer(LIST, LIST_STDOUT)
    _audit(vault_dir, ctx, 60, "init", result="ok")
    await PROVIDER.view(ctx)
    # A later line with a stray secret key and a token in the origin's query.
    _fill(
        vault_dir,
        ctx,
        1,
        "github",
        top_origin="https://github.com/login?token=abc",
        password="hunter2",
    )

    view = await PROVIDER.view(ctx)
    advanced = await PROVIDER.advanced(ctx)
    activity = (tmp_path / "activity" / "tool.jsonl").read_text(encoding="utf-8")

    assert set(view) == {"logins", "fills_today", "refused_today"}
    assert all(
        set(login) == {"id", "name", "origins", "confirm", "last_fill"} for login in view["logins"]
    )
    last = view["logins"][0]["last_fill"]
    assert set(last) == {"at", "result", "host", "is_auto"} and last["host"] == "github.com"
    assert set(advanced) == {"store", "audit", "unlock", "logins", "never_confirm"}
    for shown in (json.dumps(view), json.dumps(advanced), activity):
        for secret in SECRETS:
            assert secret not in shown, secret


@pytest.mark.parametrize(
    ("stderr", "words", "has_command"),
    [
        (
            "vault: no vault at C:\\x\\store.json; run `vault init`",
            "no vault yet: store.json is missing",
            True,
        ),
        ("vault: bad name", "store.json is malformed (bad name)", False),
    ],
)
async def test_vault_errors(cli, ctx, vault_dir, stderr, words, has_command):
    cli.answer(LIST, "", code=2, stderr=stderr)

    with pytest.raises(ToolReadError) as raised:
        await PROVIDER.view(ctx)

    assert raised.value.words == words and "C:" not in raised.value.words
    assert bool(raised.value.command) is has_command and raised.value.fix


async def test_no_local_app_data_profile(cli, ctx, monkeypatch):
    monkeypatch.setattr(provider.sys, "platform", "win32")
    monkeypatch.delenv("LOCALAPPDATA")

    with pytest.raises(ToolReadError, match="LOCALAPPDATA isn't set"):
        await PROVIDER.view(ctx)


async def test_linux_reads_the_vaults_xdg_folder(cli, ctx, vault_dir, monkeypatch):
    monkeypatch.setattr(provider.sys, "platform", "linux")
    monkeypatch.delenv("LOCALAPPDATA")

    advanced = await PROVIDER.advanced(ctx)

    assert advanced["store"]["path"] == str(vault_dir / "store.json")


async def test_last_fill_today_counts_and_activity_rows(cli, ctx, vault_dir, rows):
    cli.answer(LIST, LIST_STDOUT)
    _audit(vault_dir, ctx, 600, "init", result="ok")
    await PROVIDER.view(ctx)

    _audit(vault_dir, ctx, 50, "add", "alpaca", "ok")
    _audit(vault_dir, ctx, 49, "add", "alpaca", "added", via="agent")
    _audit(vault_dir, ctx, 48, "edit", "alpaca", "edited", via="page")
    _audit(vault_dir, ctx, 47, "password", "github", "password_changed", via="page")
    _audit(vault_dir, ctx, 46, "remove", "github", "denied", via="page")
    _fill(vault_dir, ctx, 40, "github")
    _fill(vault_dir, ctx, 30, "github", "denied")
    _fill(vault_dir, ctx, 20, "alpaca", "origin_mismatch", top_origin="https://alpaca.markets")
    _fill(vault_dir, ctx, 10, "github", confirm="auto")
    view = await PROVIDER.view(ctx)

    github, alpaca = view["logins"]
    assert github["last_fill"]["is_auto"] and github["last_fill"]["result"] == "filled"
    assert alpaca["last_fill"]["result"] == "origin_mismatch"
    assert (view["fills_today"], view["refused_today"]) == (2, 2)
    assert rows() == [
        "added Alpaca",
        "added Alpaca · Claude asked, you saved it",
        "Alpaca edited",
        "GitHub → password changed",
        "GitHub: not removed (you denied it)",
        "GitHub on github.com · you allowed it",
        "GitHub on github.com · you denied it",
        "Alpaca: origin mismatch on alpaca.markets",
        "GitHub on github.com · without the dialog (policy never)",
    ]


@pytest.mark.parametrize(
    "content",
    [
        b'{"credentials": [{"id": "hunter2 SECRET", "name": "x", "origins": []}]}',
        b'{"credentials": [{"id": "github", "name": "x"}], "note": "hunter2"}',
        b'{"credentials": "hunter2"}',
        b"\xff\xfe hunter2",  # not UTF-8
    ],
)
async def test_a_badly_shaped_store_reads_as_malformed_without_its_values(
    cli, ctx, vault_dir, content
):
    cli.answer(LIST, "")
    (vault_dir / "store.json").write_bytes(content)

    for read in (PROVIDER.view, PROVIDER.advanced):
        with pytest.raises(ToolReadError) as raised:
            await read(ctx)
        assert raised.value.words == "store.json is malformed (unexpected shape)"
        assert "hunter2" not in str(raised.value) and raised.value.__cause__ is None
        assert raised.value.__suppress_context__  # `from None`, not just no explicit cause


async def test_logins_choices_are_valued_by_id(cli, ctx, vault_dir):
    reply = await PROVIDER.choices["logins"](ctx)

    assert [o["value"] for o in reply["options"]] == ["github", "alpaca"]
    assert reply["options"][0]["label"] == "GitHub (github), github.com"
    assert reply["empty"] == ""
