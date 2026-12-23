"""The subagent transcript route: offsets reach the daemon as given; bad ones never do; GET only."""

import pytest

AGENT = "s-1a2b3c4d"
SUB = "toolu_01AbC"
URL = f"/api/agents/{AGENT}/subagents/{SUB}/transcript"


@pytest.mark.parametrize(
    ("query", "extra"),
    [("", {}), ("?after=120", {"after": 120}), ("?before=0", {"before": 0})],
)
async def test_transcript_passes_offsets_to_the_daemon(console, query, extra):
    page = {"found": True, "entries": [{"kind": "text", "text": "<b>hi</b>"}]}
    console.daemon.results["subagent_transcript"] = page
    response = await console.client.get(URL + query, headers=console.page_headers())
    assert response.status == 200
    assert await response.json() == page  # untrusted text goes through untouched, as JSON
    assert console.daemon.requests == [("subagent_transcript", {"id": AGENT, "sub": SUB, **extra})]


@pytest.mark.parametrize(
    "path",
    [
        URL + "?after=1&before=2",
        URL + "?after=-1",
        URL + "?after=x",
        URL + "?after=" + "9" * 4300,
        f"/api/agents/{AGENT}/subagents/a%2Fb/transcript",
    ],
    ids=["both", "negative", "not a number", "huge offset", "bad sub"],
)
async def test_bad_sub_or_both_offsets_are_400(console, path):
    response = await console.client.get(path, headers=console.page_headers())
    assert response.status == 400
    assert console.daemon.requests == []


async def test_transcript_is_get_only(console):
    response = await console.client.post(URL, json={}, headers=console.page_headers())
    assert response.status == 405
