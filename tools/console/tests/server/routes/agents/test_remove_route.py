"""Home's close routes: keep_worktree always, a fresh-tree check for onlyInactive, no paths out."""

import pytest

AGENT = "s-1a2b3c4d"
REMOVE = "/api/agent/remove"


def _node(agent, activity="inactive", pinned=False):
    return {"id": agent, "activity": activity, "pinned": pinned}


async def _post(console, body):
    return await console.client.post(REMOVE, json=body, headers=console.page_headers())


async def test_remove_passes_keep_worktree_and_refreshes_tree(console):
    console.services.bridge._refresh_wanted.clear()
    response = await _post(console, {"agents": [AGENT]})
    assert response.status == 200
    assert await response.json() == {"removed": [AGENT], "skipped": []}
    assert console.daemon.requests == [("remove_agent", {"id": AGENT, "keep_worktree": True})]
    assert console.services.bridge._refresh_wanted.is_set()


@pytest.mark.parametrize(
    ("node", "reason"),
    [
        (_node("s-live", activity="active"), "it's active again"),
        (_node("s-pin", pinned=True), "it's pinned"),
        (_node("main-id", activity=None), "main can't be closed"),
        (None, "it's gone already"),
        (_node("s-ok"), None),
    ],
    ids=["active", "pinned", "main", "gone", "inactive"],
)
async def test_only_inactive_skips_active_pinned_main_and_gone(console, node, reason):
    agent = node["id"] if node else "s-missing"
    console.daemon.tree = {
        "main": {"id": "main-id"},
        "managers": [node] if node and node["id"] != "main-id" else [],
    }
    response = await _post(console, {"agents": [agent], "onlyInactive": True})
    body = await response.json()
    if reason is None:
        assert body == {"removed": [agent], "skipped": []}
        assert ("remove_agent", {"id": agent, "keep_worktree": True}) in console.daemon.requests
    else:
        assert body == {"removed": [], "skipped": [{"agent": agent, "reason": reason}]}
        assert not [op for op, _ in console.daemon.requests if op == "remove_agent"]


async def test_one_daemon_refusal_is_skipped_and_the_rest_go(console):
    console.daemon.op_errors["remove_agent"] = "no such agent"
    response = await _post(console, {"agents": [AGENT, "s-2"]})
    assert (await response.json())["skipped"][0] == {"agent": AGENT, "reason": "no such agent"}
    assert len(console.daemon.requests) == 2  # the second one was still tried


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"agents": []},
        {"agents": [f"s-{n}" for n in range(26)]},
        {"agents": ["../main"]},
        {"agents": [AGENT], "onlyInactive": "yes"},
    ],
    ids=["no agents key", "empty", "26 ids", "bad id", "onlyInactive not bool"],
)
async def test_bad_bodies_are_400(console, body):
    response = await _post(console, body)
    assert response.status == 400
    assert console.daemon.requests == []


async def test_remove_check_reply_has_no_paths(console):
    console.daemon.results["remove_check"] = {
        "id": AGENT,
        "name": "Weekly plan",
        "pinned": False,
        "subagents_running": 2,
        "waits": 1,
        "has_worktree": True,
        "uncommitted": True,
        "unlanded_commits": 3,
        "branch": "mgr/x",
        "target": "main",
        "worktree": "C:\\secret\\path",
    }
    response = await console.client.get(
        f"/api/agent/remove-check?agent={AGENT}", headers=console.page_headers()
    )
    body = await response.json()
    assert body == {
        "name": "Weekly plan",
        "pinned": False,
        "subagentsRunning": 2,
        "waits": 1,
        "hasWorktree": True,
        "uncommitted": True,
        "unlandedCommits": 3,
        "branch": "mgr/x",
        "target": "main",
    }
    bad = await console.client.get(
        "/api/agent/remove-check?agent=../x", headers=console.page_headers()
    )
    assert bad.status == 400
