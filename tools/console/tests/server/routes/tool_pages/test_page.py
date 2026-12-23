"""GET /api/tools/<tool>/page and POST /api/tools/<tool>/check with a fake provider and setup."""

import pytest

from signal_console.server.routes.tool_pages import common
from signal_console.server.tool_pages import ToolReadError


class FakeProvider:
    """A provider whose view fails with the words, fix and command the page should show."""

    tool = "fake"

    async def view(self, ctx):
        raise ToolReadError("x", "fix it", "cmd")

    async def advanced(self, ctx):
        return {"extra": 1}


@pytest.fixture
def fake_page(pages, monkeypatch):
    monkeypatch.setattr(common, "providers", lambda: {"fake": FakeProvider()})
    pages.canned("status", [{"id": "fake", "state": "active", "active": True, "wired": True}])
    pages.canned("config", [{"id": "limit", "value": 3}])
    return pages


async def test_each_part_fails_on_its_own(fake_page):
    response = await fake_page.get("/api/tools/fake/page")
    body = await response.json()

    assert response.status == 200
    assert body["view"] == {"ok": False, "error": "x", "fix": "fix it", "command": "cmd"}
    assert body["status"]["ok"] and body["status"]["data"]["row"]["id"] == "fake"
    assert body["settings"] == {"ok": True, "data": [{"id": "limit", "value": 3}]}
    assert body["activity"] == {"ok": True, "data": {"rows": [], "more": False}}
    assert body["advanced"] == {"ok": True, "data": {"extra": 1}}


@pytest.mark.parametrize(
    ("path", "status", "keys"),
    [
        ("/api/tools/fake/page?parts=advanced", 200, {"tool", "advanced"}),
        ("/api/tools/fake/page?parts=bogus", 400, None),
        ("/api/tools/fake/page?parts=activity&before=" + "9" * 41, 400, None),
        ("/api/tools/nothing/page", 404, None),
    ],
)
async def test_parts_query_and_bad_requests(fake_page, path, status, keys):
    response = await fake_page.get(path)

    assert response.status == status
    if keys is not None:
        assert set(await response.json()) == keys


async def test_settings_list_without_a_schema_is_empty(fake_page):
    fake_page.canned("config", exit_code=2, stderr="setup: error: 'fake' has no settings")

    body = await (await fake_page.get("/api/tools/fake/page?parts=settings")).json()

    assert body["settings"] == {"ok": True, "data": []}


async def test_check_again_reads_fresh_and_records_a_row(fake_page):
    first = await (await fake_page.post("/api/tools/fake/check", {})).json()
    fake_page.canned("status", [{"id": "fake", "state": "down", "active": True, "wired": True}])
    second = await (await fake_page.post("/api/tools/fake/check", {})).json()

    assert first["data"]["row"]["state"] == "active" and second["data"]["row"]["state"] == "down"
    assert [r["text"] for r in fake_page.activity("fake")] == [
        "Check again: Down",
        "Check again: Active",
    ]
