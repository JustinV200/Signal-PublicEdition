"""The KeyForge provider: the check's summary plus the output folder, and its activity rows."""

import json

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.tool_pages import ToolReadError
from signal_console.server.tool_pages.desk.keyforge import PROVIDER, provider

CHECK = ("keyforge", "check")
READY = {
    "words": "ready: model 705 MB, 1 adapter",
    "fix": None,
    "command": None,
    "model_dir": "C:\\m",
    "users_dir": "C:\\u",
    "model_files": {"best_model.pt": 739246080, "cont_stats.json": 2048},
    "tokenizer_cached": True,
    "adapters": [{"name": "alex", "bytes": 5, "modified": "2026-12-01T00:00:00+00:00", "x": 1}],
    "output_dir": "C:\\o",
}


@pytest.fixture
def cli(monkeypatch):
    PROVIDER._seen = None  # each test starts from a first read
    return FakeCli(monkeypatch, provider)


def _csv(ctx, name, text="head\na\nb\n"):
    folder = ctx.repo_root / "tools/keyforge/output"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)


@pytest.mark.parametrize("kind", ["ready", "missing"])
async def test_view_from_check(cli, ctx, kind):
    summary = dict(READY)
    if kind == "missing":
        summary.update(
            words="best_model.pt not found",
            fix="Put it there.",
            model_files={"best_model.pt": None, "cont_stats.json": 2048},
        )
    cli.answer(CHECK, json.dumps(summary), code=0 if kind == "ready" else 1)
    _csv(ctx, "notes.csv")

    view = await PROVIDER.view(ctx)

    assert view["check"]["ok"] is (kind == "ready")
    assert view["model_files"]["best_model.pt"] == (739246080 if kind == "ready" else None)
    assert view["adapters"] == [{k: READY["adapters"][0][k] for k in ("name", "bytes", "modified")}]
    assert view["output"]["total"] == 1
    assert view["output"]["files"][0]["rows"] == 2


async def test_a_config_error_raises_with_the_checks_words(cli, ctx):
    summary = {
        "words": "keyforge.toml: unknown key(s) ['models']",
        "fix": "Fix it.",
        "command": None,
    }
    cli.answer(CHECK, json.dumps(summary), code=1)

    with pytest.raises(ToolReadError) as raised:
        await PROVIDER.view(ctx)

    assert raised.value.words == summary["words"] and raised.value.fix == "Fix it."


async def test_new_csv_writes_one_activity_row(cli, ctx, rows):
    cli.answer(CHECK, json.dumps(READY))
    _csv(ctx, "old.csv")
    await PROVIDER.view(ctx)

    _csv(ctx, "notes.csv")
    await PROVIDER.view(ctx)
    await PROVIDER.view(ctx)

    assert rows() == ["notes.csv written (2 keystrokes)"]
