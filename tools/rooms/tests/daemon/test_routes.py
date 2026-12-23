"""Route discovery, bad-module refusal, the caller rules and the test-signing gate."""

import asyncio
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_rooms import paths
from signal_rooms.daemon.api.request import Request
from signal_rooms.daemon.api.route_slots import RouteSlots
from signal_rooms.daemon.api.route_table import (
    RouteTableError,
    build_route_table,
    discover_route_modules,
    dispatch,
)
from signal_rooms.daemon.api.route_types import (
    ANY_CALLER,
    CONSOLE_ONLY,
    Caller,
    CallerRefused,
    Route,
)
from signal_rooms.daemon.api.signing_gate import (
    TEST_SIGNING_ENV,
    TEST_SIGNING_MARKER,
    is_test_signing_on,
)


def _route(path="/x", callers=ANY_CALLER):
    return Route(path, lambda context, body: {"ok": True}, callers)


def test_core_routes_are_discovered():
    table = build_route_table(discover_route_modules())
    assert {"/status", "/hello", "/peers", "/reload"} <= set(table)


@pytest.mark.parametrize(
    "modules",
    [
        [
            SimpleNamespace(__name__="a", ROUTES=[_route()]),
            SimpleNamespace(__name__="b", ROUTES=[_route()]),
        ],
        [SimpleNamespace(__name__="no_routes")],
        [SimpleNamespace(__name__="bad_path", ROUTES=[_route("/Bad Path")])],
    ],
    ids=["duplicate path", "no ROUTES", "bad path"],
)
def test_bad_route_modules_refused(modules):
    with pytest.raises(RouteTableError):
        build_route_table(modules)


@pytest.mark.parametrize(
    ("callers", "caller", "test_signing", "allowed"),
    [
        (CONSOLE_ONLY, Caller.CLI, False, False),
        (CONSOLE_ONLY, Caller.CLI, True, True),
        (CONSOLE_ONLY, Caller.CONSOLE, False, True),
        (ANY_CALLER, Caller.CLI, False, True),
        (ANY_CALLER, Caller.CONSOLE, False, True),
    ],
)
def test_caller_rules(callers, caller, test_signing, allowed):
    table = {"/x": _route(callers=callers)}
    context = SimpleNamespace(test_signing=test_signing)
    run = dispatch(table, context, Request("/x", {}, caller), RouteSlots(table))
    if allowed:
        assert asyncio.run(run) == {"ok": True}
    else:
        with pytest.raises(CallerRefused):
            asyncio.run(run)


@pytest.mark.parametrize(
    ("env", "marker", "expected"),
    [
        ("1", True, True),
        (None, True, False),
        ("true", True, False),
        ("1", False, False),
    ],
)
def test_signing_gate(tmp_path, monkeypatch, env, marker, expected):
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    if marker:
        (state_dir / TEST_SIGNING_MARKER).write_text("", encoding="utf-8")
    if env is None:
        monkeypatch.delenv(TEST_SIGNING_ENV, raising=False)
    else:
        monkeypatch.setenv(TEST_SIGNING_ENV, env)
    assert is_test_signing_on(state_dir) is expected


def _spellings(real: Path, tmp_path: Path, monkeypatch) -> dict[str, str]:
    """Other ways to write the real state dir's path (Windows-only forms skipped elsewhere)."""
    forms = {
        "exact": str(real),
        "trailing separator": str(real) + os.sep,
        "dotted": str(real / "." / "..") + os.sep + real.name,
    }
    if os.name == "nt":
        drive, rest = os.path.splitdrive(str(real))
        forms["upper case"] = str(real).upper()
        forms["long-path prefix"] = "\\\\?\\" + str(real)
        forms["localhost share"] = "\\\\localhost\\" + drive[0] + "$" + rest
        junction = tmp_path / "junction"
        made = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junction), str(real)], capture_output=True
        )
        if made.returncode == 0:
            forms["junction"] = str(junction)
    monkeypatch.chdir(real.parent)
    forms["relative"] = real.name
    return forms


def test_signing_gate_is_off_for_every_spelling_of_the_real_state_dir(tmp_path, monkeypatch):
    real = tmp_path / "real-state"
    real.mkdir()
    (real / TEST_SIGNING_MARKER).write_text("", encoding="utf-8")
    monkeypatch.setattr(paths, "DEFAULT_STATE_DIR", real)
    monkeypatch.setenv(TEST_SIGNING_ENV, "1")
    for label, spelling in _spellings(real, tmp_path, monkeypatch).items():
        assert is_test_signing_on(Path(spelling)) is False, label
