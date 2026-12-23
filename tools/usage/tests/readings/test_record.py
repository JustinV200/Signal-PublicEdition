"""Tests for `usage record`: what the agent stream may write, and what it can't."""

import json
from datetime import timedelta

import pytest

from usage.readings import run_record
from usage.times import local_now


def _body(**fields):
    return json.dumps({"source": "stream", **fields}).encode()


def test_record_writes_windows_and_cost(tmp_path):
    now = local_now().replace(microsecond=0)
    state_file = tmp_path / "usage.json"
    resets = (now + timedelta(days=2)).timestamp()
    windows = {"seven_day": {"utilization": 0.67, "resets_at": resets}}
    assert run_record(_body(windows=windows, cost_usd=0.25), state_file, now) == 0
    assert run_record(_body(cost_usd=0.5), state_file, now) == 0
    state = json.loads(state_file.read_text())
    assert state["seven_day"]["used_pct"] == 67.0
    assert state["seven_day"]["source"] == "stream"
    assert state["five_hour"] is None  # a window that never arrived is no reading, not zero
    assert state["cost_by_day"] == {now.date().isoformat(): 0.75}


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        json.dumps({"source": "status_line", "cost_usd": 1}).encode(),
        _body(cost_usd=-1),
        _body(windows=[1]),
    ],
)
def test_record_rejects_bad_input(tmp_path, capsys, raw):
    state_file = tmp_path / "usage.json"
    assert run_record(raw, state_file, local_now()) == 2
    assert not state_file.exists()
    assert "usage record:" in capsys.readouterr().err
