"""The route registry refuses a bad route module at start (plan D12).

Each case writes a throwaway routes package (with a subpackage, as controls/
is) to tmp_path and runs discovery on it. The real registry's routes are
pinned in tests/server/remote/test_phone_guard.py.
"""

import importlib
import uuid

import pytest

from signal_console.server.routes import RouteRegistryError, discover_routes

HANDLER = "async def handler(request):\n    return None\n"
SPEC = "from signal_console.server.routes import RouteSpec\n" + HANDLER


def _routes(door: object) -> str:
    return SPEC + f"ROUTES = (RouteSpec('GET', '/api/x', handler, {door!r}),)\n"


@pytest.mark.parametrize(
    ("modules", "words"),
    [
        ({"one.py": _routes("local"), "sub/two.py": _routes("remote")}, "declared by both"),
        ({"one.py": _routes(None)}, "door"),
        ({"one.py": _routes("phone")}, "door"),
        ({"one.py": HANDLER}, "no ROUTES"),
    ],
    ids=["duplicate path", "no door", "unknown door", "no ROUTES"],
)
def test_discovery_refuses_a_bad_module(tmp_path, monkeypatch, modules, words):
    package = f"fake_routes_{uuid.uuid4().hex}"  # a fresh name, so no import cache is shared
    for relative, text in {"__init__.py": "", "sub/__init__.py": "", **modules}.items():
        path = tmp_path / package / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(RouteRegistryError, match=words):
        discover_routes(importlib.import_module(package))
