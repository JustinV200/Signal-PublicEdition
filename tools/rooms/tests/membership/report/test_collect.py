"""The collectors on canned output: failures become null, private fields are dropped."""

import json
import logging
from pathlib import Path

from signal_rooms.membership.report import collect
from signal_rooms.membership.report.build import RoomSharing, build_report
from signal_rooms.membership.report.collect import claude, gpu, signal_tools
from signal_rooms.membership.report.optin import OptIn

_EMAIL, _ORG = "someone@example.com", "Secret Organisation"


def test_failed_commands_become_null(monkeypatch, tmp_path):
    monkeypatch.setattr(gpu, "run_text", lambda *a, **k: None)
    monkeypatch.setattr(gpu, "_registry_gpus", list)
    for module in (claude, signal_tools):
        monkeypatch.setattr(module, "run_json", lambda *a, **k: None)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    facts = collect.collect_facts(tmp_path / "not-there")
    report = build_report(facts, OptIn(), RoomSharing(None))
    assert report["tools"] == [] and report["computer"]["gpus"] == []
    assert report["computer"]["disk_gb"] is None
    assert set(report["claude"].values()) == {None}


def test_claude_info_keeps_only_the_plan(monkeypatch, caplog):
    auth = {"email": _EMAIL, "orgName": _ORG, "orgId": "o-1", "planTier": "max_20x"}
    usage = {"windows": {"five_hour": {"used_pct": 17.5}, "seven_day": None}}

    def fake_run(command, timeout_s):
        return json.loads(json.dumps(auth if "auth" in (command or []) else usage))

    monkeypatch.setattr(claude, "run_json", fake_run)
    caplog.set_level(logging.DEBUG)
    info = claude.claude_info()
    assert info == {"plan": "max_20x", "five_hour_left_pct": 80, "weekly_left_pct": None}
    assert _EMAIL not in caplog.text and _ORG not in caplog.text


def test_odd_names_are_dropped(monkeypatch, tmp_path):
    # schema fail, could be an address, half an emoji (\udc80: a name Linux can hold too)
    for name in ("good", " padded", "me@example.com", "bad\udc80"):
        folder = tmp_path / ".claude" / "skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("x", encoding="utf-8")
    servers = dict.fromkeys(("mail", "@scope/pkg", r"C:\tools\x", "a/b", "bad\ud800"), {})
    (tmp_path / ".claude.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(signal_tools, "REPO_ROOT", tmp_path / "repo")
    monkeypatch.setattr(collect, "active_tools", lambda: [{"id": "Bad Id", "name": "x"}])
    monkeypatch.setattr(collect, "claude_info", lambda: {"plan": "p" * 40})
    monkeypatch.setattr(collect, "computer", lambda disk: _computer())
    facts = collect.collect_facts(tmp_path)
    assert facts["skills"] == ["good"] and facts["tools"] == []
    assert facts["mcp_servers"] == ["mail"]
    assert facts["claude"]["plan"] is None


def _computer() -> dict:
    empty = dict.fromkeys(("os", "cpu", "cores", "ram_gb", "disk_gb", "disk_free_gb"))
    return {**empty, "gpus": []}


def test_a_failing_collection_keeps_what_we_had(tmp_path, caplog):
    outcomes = [None, None, {"new": 1}, None]  # None: the collector raises

    def one(_):
        outcome = outcomes.pop(0)
        if outcome is None:
            raise OverflowError("boom")
        return outcome

    collector = collect.BackgroundCollector(one, {"empty": 1}, lambda job: job())
    now, seen = [0.0], []
    for _ in range(4):
        now[0] += 3601
        collector.refresh(tmp_path, lambda: now[0])
        seen.append(collector.facts)
    assert seen == [{"empty": 1}, {"empty": 1}, {"new": 1}, {"new": 1}]
    assert caplog.text.count("collecting failed") == 2  # once per streak


def test_a_thread_that_cannot_start_is_tried_again(tmp_path):
    starts = [None, lambda job: job()]

    def start(job):
        run = starts.pop(0)
        if run is None:
            raise RuntimeError("can't start new thread")
        run(job)

    collector = collect.BackgroundCollector(lambda _: {"new": 1}, {}, start)
    for _ in range(2):
        collector.refresh(tmp_path, lambda: 0.0)
    assert collector.facts == {"new": 1}
