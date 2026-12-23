"""Measures what opening Settings > Tools and flipping a switch cost: setup calls, estimated
processes and time, against the fake setup CLI (status takes 1.5 s, list 0.5 s, like the real one).

Not collected by the normal suite (the name doesn't start with `test_`); run it by name, from
tools/console:

    MEASURE_FLOW=before|after MEASURE_OUT=<file> uv run --frozen pytest \
        tests/perf/measure_tools_open.py -s -q

`before` sends the requests today's page sends; `after` sends the ones the cached page sends.
"""

import asyncio
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

FAKE_CLI = str(Path(__file__).parents[1] / "fakes" / "fake_setup_switches.py")
TOOLS_JSON = Path(__file__).parents[3] / "setup" / "src" / "signal_setup" / "data" / "tools.json"
FLOW = os.environ.get("MEASURE_FLOW", "after")
SWITCHES = "/api/tools/switches"
STATUS_S, LIST_S = 1.5, 0.5


def _ids() -> list[str]:
    """The 20 tool ids with a verify check (every tool but the console itself)."""
    tools = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))["tools"]
    return [t["id"] for t in tools if t["id"] != "console"]


@pytest.fixture
def measured(console, monkeypatch):
    """The console with its setup runner on the fake, canned for 20 active tools."""
    monkeypatch.setattr(console.services.setup, "_prefix", [sys.executable, FAKE_CLI])
    folder = console.state_dir
    ids = _ids()
    rows = [{"id": i, "name": i.title(), "state": "active", "active": True} for i in ids]
    (folder / "status.json").write_text(json.dumps(rows))
    (folder / "list.json").write_text(json.dumps([{"id": i, "needs": []} for i in ids]))
    (folder / "active.json").write_text(
        json.dumps({"tool": "vault", "active": False, "switched": ["vault"], "messages": []})
    )
    (folder / "status-delay").write_text(str(STATUS_S))
    (folder / "list-delay").write_text(str(LIST_S))
    return console, ids


async def _get(console, path):
    response = await console.client.get(path, headers=console.page_headers())
    await response.read()
    assert response.status < 400, f"GET {path} answered {response.status}"


async def _post(console, path, body):
    response = await console.client.post(path, json=body, headers=console.page_headers())
    await response.read()  # the whole NDJSON body, for /api/setup/run
    assert response.status < 400, f"POST {path} answered {response.status}"


async def _open_tools(console) -> None:
    if FLOW == "before":
        first = [
            _post(console, "/api/setup/run", {"command": "status"}),
            _get(console, SWITCHES),
            _get(console, SWITCHES),
        ]
        await asyncio.gather(*first)
        await _get(console, SWITCHES)  # the re-read once the status answers (reloadKey)
    else:
        await asyncio.gather(
            _get(console, "/api/setup/status"), _get(console, SWITCHES), _get(console, SWITCHES)
        )


async def _show_tab_flip(console) -> None:
    await _post(console, SWITCHES, {"tool": "browser", "showTab": True})


async def _active_flip(console) -> None:
    await _post(console, SWITCHES, {"tool": "vault", "active": False})


def _calls(console) -> list[list[str]]:
    path = console.state_dir / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _count(calls, ids) -> tuple[dict[str, int], int]:
    """Setup calls by command, and the estimated processes (2 per call plus the verifies)."""
    by_command: dict[str, int] = {}
    processes = 0
    for args in calls:
        by_command[args[0]] = by_command.get(args[0], 0) + 1
        processes += 2
        if args[0] == "status":
            processes += (
                len(args[args.index("--only") + 1].split(",")) if "--only" in args else len(ids)
            )
    return by_command, processes


async def _run(console, ids, name, action, lines) -> None:
    (console.state_dir / "calls.jsonl").unlink(missing_ok=True)
    start = time.perf_counter()
    await action(console)
    millis = (time.perf_counter() - start) * 1000
    by_command, processes = _count(_calls(console), ids)
    lines.append(f"{name:<14} calls={by_command} processes~{processes} ms={millis:.0f}")


async def _background(console, ids, lines) -> None:
    """What runs after the active flip answered: poll up to 5 s for new setup calls."""
    answered = len(_calls(console))
    start = time.perf_counter()
    while time.perf_counter() - start < 5:
        await asyncio.sleep(0.25)
        if any(c[0] == "status" for c in _calls(console)[answered:]):
            await asyncio.sleep(0.5)  # let a sibling call show up
            break
    by_command, processes = _count(_calls(console)[answered:], ids)
    lines.append(f"{'background':<14} calls={by_command} processes~{processes}")


async def test_measure(measured) -> None:
    console, ids = measured
    if FLOW == "after":
        snapshot = pytest.importorskip("signal_console.setup_snapshot")
        rows = json.loads((console.state_dir / "status.json").read_text())
        saved = console.state_dir / snapshot.SNAPSHOT_FILE
        checked = datetime.now(UTC).isoformat()
        saved.write_text(
            json.dumps(
                {"status": rows, "autostart": [], "autostartError": None, "checkedAt": checked}
            )
        )
        cache = snapshot.status_cache_for(console.services.setup)
        cache.attach_file(saved)
        assert cache.peek() is not None
    lines = [f"flow={FLOW}"]
    await _run(console, ids, "cold-open", _open_tools, lines)
    await _run(console, ids, "warm-open", _open_tools, lines)
    await _run(console, ids, "show-tab-flip", _show_tab_flip, lines)
    await _run(console, ids, "active-flip", _active_flip, lines)
    await _background(console, ids, lines)
    report = "\n".join(lines)
    print("\n" + report)
    if os.environ.get("MEASURE_OUT"):
        Path(os.environ["MEASURE_OUT"]).write_text(report + "\n", encoding="utf-8")
