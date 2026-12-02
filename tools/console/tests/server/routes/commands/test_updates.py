"""The update routes: hidden outside the public edition, streamed apply/undo, 409 when refused."""

import json

import pytest
from conftest import fake_post_tools
from fakes.git_repos import Repos, git, make_repos

from signal_console.updates import UpdateService

ROUTES = [
    ("GET", "/api/updates"),
    ("POST", "/api/updates/check"),
    ("POST", "/api/updates/apply"),
    ("POST", "/api/updates/undo"),
    ("GET", "/api/updates/prompt"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_routes_are_404_in_the_private_edition(console, method, path) -> None:
    response = await console.client.request(method, path, headers=console.page_headers())
    assert response.status == 404


async def _stream(console, path: str) -> tuple[int, list[dict]]:
    response = await console.client.post(path, headers=console.page_headers())
    if response.status != 200:
        return response.status, []
    return 200, [json.loads(line) for line in (await response.text()).splitlines()]


async def test_update_and_undo_stream_their_log(console, tmp_path) -> None:
    repos: Repos = make_repos(tmp_path / "repos")
    (repos.clone / ".signal-edition").write_text("public\n", encoding="utf-8")
    git(repos.clone, "add", "-A")
    git(repos.clone, "commit", "-q", "-m", "public edition")
    repos.publish("tools/mail/x.py", "x = 1\n")
    ended: list[str] = []
    service = UpdateService(
        repos.clone,
        tmp_path / "update.json",
        fake_post_tools(),
        repos.upstream_url,
        on_stream_end=lambda: ended.append("restart"),
    )
    object.__setattr__(console.services, "updates", service)  # Services is frozen

    response = await console.client.post("/api/updates/check", headers=console.page_headers())
    assert (await response.json())["state"] == "available"
    status, records = await _stream(console, "/api/updates/apply")
    assert status == 200 and records[-1] == {"exit": 0}
    assert any(record.get("line", "").startswith("Updated to") for record in records)
    assert (await _stream(console, "/api/updates/apply"))[0] == 409  # nothing left to apply

    status, records = await _stream(console, "/api/updates/undo")
    assert status == 200 and records[-1] == {"exit": 0}
    assert (await _stream(console, "/api/updates/undo"))[0] == 409  # nothing left to undo
    # The restart may start only after each reply's {"exit"} went out.
    assert ended == ["restart", "restart"]
    prompt = await console.client.get("/api/updates/prompt", headers=console.page_headers())
    assert "git fetch upstream main" in (await prompt.json())["prompt"]
