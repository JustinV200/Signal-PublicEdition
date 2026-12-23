"""`trading-desk backfill-reasoning`: refuses an old schema, dry run by default, and backs
desk.db up before the first model call. The model is a fake; paths are temp files."""

import sqlite3
from pathlib import Path

import pytest

from trading_desk.agents.runtime import AgentResult
from trading_desk.cli.backfill import BackfillPaths, run_backfill
from trading_desk.store import open_db

ANSWER = {
    "catalyst": "earnings beat",
    "why": "momentum",
    "risks": "gap down",
    "exit_plan": "stop",
    "sizing": "small",
}
CONFIG = '[[books]]\nname = "a"\nmode = "paper"\npot = 100\npreset = "balanced"\n'
CONFIG += 'key_id = "KEYID1"\nsecret_key = "SECRET2"\n'


def _paths(tmp_path: Path, version: int) -> BackfillPaths:
    """A desk.db at `version` with one unsummarised thesis, plus a minimal config.toml."""
    db = open_db(tmp_path / "desk.db")
    with db:
        db.execute(
            "INSERT INTO books (name, mode, pot_cents, preset) VALUES ('a', 'paper', 1, 'x')"
        )
        db.execute(
            "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
            "VALUES (1, 'XYZ', 'equity', 'buy', '1', 'td-1')"
        )
        db.execute(
            "INSERT INTO theses (trade_id, expected_gain_pct, stop, target, probability, "
            "horizon, rationale, usage_out_action) VALUES (1, 5, '9', '12', 0.7, 'x', 'r', 'sell')"
        )
        if version < 10:
            db.execute("DELETE FROM schema_version WHERE version = 10")
    db.close()
    (tmp_path / "config.toml").write_text(CONFIG, encoding="utf-8")
    return BackfillPaths(
        tmp_path / "desk.db", tmp_path / "bk", tmp_path / "config.toml", tmp_path / "logs"
    )


@pytest.mark.parametrize(
    ("version", "apply", "code", "calls", "has_backup"),
    [(9, True, 1, 0, False), (10, False, 0, 0, False), (10, True, 0, 1, True)],
)
def test_backfill_command_refuses_old_schema_and_backs_up_before_writing(
    tmp_path, capsys, version, apply, code, calls, has_backup
):
    paths = _paths(tmp_path, version)
    seen: list[bool] = []

    async def run(request, log):
        seen.append(paths.backups_dir.is_dir() and any(paths.backups_dir.iterdir()))
        return AgentResult(ANSWER, "c")

    assert run_backfill(paths, apply, run) == code
    assert seen == [True] * calls  # the backup already existed at every call
    assert paths.backups_dir.exists() is has_backup
    out = capsys.readouterr().out
    if not apply and version == 10:
        assert "would summarise 1" in out
    with sqlite3.connect(paths.db) as db:
        by = db.execute("SELECT reasoning_by FROM theses").fetchone()[0]
    assert by == ("summarised" if calls else "")
