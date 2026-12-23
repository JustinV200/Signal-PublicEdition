"""`trading-desk stats`: per book and source, open/closed counts, win rate and realized P&L."""

import json
from pathlib import Path

import pytest

from trading_desk.books import source_stats
from trading_desk.cli import main, stats
from trading_desk.store import connect, current_version, open_db

CLOSED = "2026-12-08T20:00:00+00:00"
# (source or None for a row written without one, closed, pnl_cents)
TRADES = [
    ("news", CLOSED, 500),
    ("news", CLOSED, -300),
    ("news", CLOSED, None),  # closed, P&L not recorded yet: not scored
    ("news", None, None),
    ("big_move", CLOSED, -100),
    (None, None, None),  # older or adopted row: the migration's default
]


def _desk_db(path: Path) -> None:
    db = open_db(path)
    with db:
        db.execute(
            "INSERT INTO books (name, mode, pot_cents, preset) VALUES ('a', 'paper', 1, 'x')"
        )
        for n, (source, closed, pnl) in enumerate(TRADES):
            columns = "book_id, symbol, instrument, side, qty, client_order_id, closed, pnl_cents"
            values = [1, "XYZ", "equity", "buy", "1", f"td-{n}", closed, pnl]
            if source is not None:
                columns, values = f"{columns}, source", [*values, source]
            marks = ", ".join("?" * len(values))
            db.execute(f"INSERT INTO trades ({columns}) VALUES ({marks})", values)
    db.close()


def test_stats_group_by_book_and_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "desk.db"
    _desk_db(path)
    db = open_db(path)
    rows = {row.source: row for row in source_stats(db)}
    db.close()
    news = rows["news"]
    assert (news.open_count, news.closed_count, news.scored, news.wins) == (1, 3, 2, 1)
    assert (news.pnl_cents, news.win_rate, news.avg_pnl_cents) == (200, 0.5, 100)
    assert (rows["unknown"].open_count, rows["unknown"].win_rate) == (1, None)
    monkeypatch.setattr(stats, "DB_PATH", path)
    assert main(["stats"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert "a\tnews\t1\t3\t50% of 2\t$+2.00\t$+1.00" in out
    assert "a\tunknown\t1\t0\tn/a\tn/a\tn/a" in out
    assert main(["stats", "--json"]) == 0
    reply = json.loads(capsys.readouterr().out)
    news_row = {"book": "a", "source": "news", "open": 1, "closed": 3}
    news_row |= {"scored": 2, "wins": 1, "pnl_cents": 200}
    assert news_row in reply["rows"] and reply["words"] is None
    monkeypatch.setattr(stats, "DB_PATH", tmp_path / "missing.db")
    assert main(["stats", "--json"]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["rows"] == [] and reply["words"].startswith("no trades yet")


def test_stats_refuses_an_older_desk_db_without_migrating_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "desk.db"
    db = open_db(path)
    with db:  # recorded as schema v4: stats must report it, never migrate it
        db.execute("DELETE FROM schema_version WHERE version > 4")
    db.close()
    monkeypatch.setattr(stats, "DB_PATH", path)
    assert main(["stats"]) == 1
    db = connect(path)
    assert current_version(db) == 4
    db.close()
