"""The phone door's guard and route list, as security tables: who gets in, and what exists there."""

import pytest

from signal_console.server import SESSION_TOKEN_HEADER, build_app
from signal_console.server.remote import (
    IDENTITY_HEADER,
    LOCAL_ONLY,
    PHONE_ONLY,
    REMOTE_ALLOWED,
    route_names,
)

from .conftest import HOST, LOGIN, ORIGIN
from .rooms_table import NOT_THERE, ON_PHONE, ROOMS_ON_PHONE

GOOD = "good"


def _headers(phone, case: str, token: str) -> dict[str, str]:
    """The headers of a request through Serve, with one thing wrong (or none, for GOOD)."""
    headers = {"Host": f"{HOST}:8443", IDENTITY_HEADER: LOGIN, "Origin": ORIGIN}
    headers[SESSION_TOKEN_HEADER] = token
    changes: dict[str, dict[str, str | None]] = {
        GOOD: {},
        "host without port": {"Host": HOST},
        "loopback host": {"Host": f"127.0.0.1:{phone.client.port}"},
        "other port": {"Host": f"{HOST}:443"},
        "rebinding host": {"Host": "evil.example:8443"},
        "no identity": {IDENTITY_HEADER: None},  # Funnel or a tagged device
        "wrong identity": {IDENTITY_HEADER: "someone@example.com"},
        "http origin": {"Origin": f"http://{HOST}:8443"},
        "other origin": {"Origin": "https://evil.example"},
        "audiohub origin": {"Origin": f"https://{HOST}"},
        "no origin": {"Origin": None},
        "no token": {SESSION_TOKEN_HEADER: None},
        "desktop token": {SESSION_TOKEN_HEADER: phone.console.token},
    }
    for name, value in changes[case].items():
        if value is None:
            headers.pop(name)
        else:
            headers[name] = value
    return headers


@pytest.mark.parametrize(
    ("method", "path", "case", "expected"),
    [
        ("GET", "/api/state", GOOD, 200),
        ("GET", "/api/state", "host without port", 200),
        ("GET", "/api/state", "no origin", 200),  # a GET may leave Origin out
        ("GET", "/api/state", "loopback host", 403),
        ("GET", "/api/state", "other port", 403),
        ("GET", "/api/state", "rebinding host", 403),
        ("GET", "/api/state", "no identity", 403),
        ("GET", "/api/state", "wrong identity", 403),
        ("GET", "/api/state", "other origin", 403),
        ("GET", "/api/state", "no token", 401),
        ("GET", "/api/state", "desktop token", 401),
        ("GET", "/api/events", "desktop token", 401),
        ("POST", "/api/send", GOOD, 202),
        ("POST", "/api/send", "no origin", 403),
        ("POST", "/api/send", "http origin", 403),
        ("POST", "/api/send", "audiohub origin", 403),
        ("POST", "/api/send", "no token", 401),
        ("POST", "/api/send", "desktop token", 401),
        ("POST", "/api/away", "no identity", 403),
        ("POST", "/api/action", "desktop token", 401),
        ("POST", "/api/full-auto", "no token", 401),
        ("POST", "/api/full-auto", "desktop token", 401),
        ("POST", "/api/full-auto", "no origin", 403),
        ("GET", "/api/throttled-mode", "no token", 401),
        ("POST", "/api/throttled-mode", "desktop token", 401),
        ("POST", "/api/throttled-mode", "no origin", 403),
        ("POST", "/api/login", "no origin", 403),
        ("POST", "/api/remote/pair", "wrong identity", 403),
        ("POST", "/api/remote/login-key", "no token", 401),  # no device token either
        ("GET", "/", GOOD, 200),
        ("GET", "/?r=2", GOOD, 200),  # the app's fresh load after a failed one
        ("GET", "/", "no identity", 403),
        ("GET", "/", "rebinding host", 403),
        ("GET", "/index.html", GOOD, 404),  # the desktop page isn't served here
        ("GET", "/assets/mobile.js", GOOD, 200),
    ],
)
async def test_phone_guard_admits_only_the_owner_through_serve(phone, method, path, case, expected):
    token = await phone.sign_in()
    headers = _headers(phone, case, token)
    response = await phone.client.request(method, path, headers=headers, json={"text": "hi"})
    assert response.status == expected
    assert "Access-Control-Allow-Origin" not in response.headers
    assert "Set-Cookie" not in response.headers
    if expected in (401, 403):
        # Refused and closed, and no local path (the desktop's openCommand) in the words.
        assert response.headers.get("Connection", "").lower() == "close"
        assert "openCommand" not in await response.text()


@pytest.mark.parametrize(
    ("case", "logged"),
    [
        ("wrong identity", "'someone@example.com'"),
        ("no identity", "none sent"),
        ("rebinding host", "'evil.example:8443'"),
    ],
)
async def test_refused_host_or_login_is_logged_as_it_arrived(phone, caplog, case, logged):
    # So server.log tells a typo in remote.json from Serve not sending the header.
    token = await phone.sign_in()
    await phone.client.get("/api/state", headers=_headers(phone, case, token))
    assert logged in caplog.text
    assert token not in caplog.text


@pytest.mark.parametrize(("method", "path"), sorted(LOCAL_ONLY))
async def test_local_only_routes_dont_exist_on_the_phone_door(phone, method, path):
    token = await phone.sign_in()
    headers = _headers(phone, GOOD, token)
    response = await phone.client.request(method, path, headers=headers, json={})
    assert response.status == 404


# Pinned by hand, not read from the registry: a route added, removed or moved
# between doors fails here, so the change shows up in review.
PINNED_REMOTE = {
    ("GET", "/{tail}"),  # mobile.html and its files only
    ("POST", "/api/login"),
    ("GET", "/api/state"),
    ("GET", "/api/events"),
    ("POST", "/api/send"),
    ("POST", "/api/away"),
    ("POST", "/api/action"),
    ("GET", "/api/devices"),
    ("POST", "/api/agent/send"),
    ("POST", "/api/agent/clear"),
    ("POST", "/api/agent/restart"),
    ("POST", "/api/agent/start-main"),
    ("POST", "/api/agent/opened"),  # the phone's chat reports opens and reads too
    ("POST", "/api/agent/read"),
    ("POST", "/api/approve"),
    ("POST", "/api/question/answer"),
    ("POST", "/api/full-auto"),
    # only limits how many agents work at once
    ("GET", "/api/throttled-mode"),
    ("POST", "/api/throttled-mode"),
    ("GET", "/api/settings/appearance"),
    ("POST", "/api/settings/appearance"),
    # refuses on the phone: the Allow window is on the PC
    ("POST", "/api/agent/owner-start"),
    ("POST", "/api/agent/owner-start/result"),
    ("POST", "/api/agent/private-start"),
}
PINNED_LOCAL_ONLY = {
    # a desktop shell's door on the PC, with its own key
    ("GET", "/api/desktop/events"),
    ("POST", "/api/desktop/send"),
    ("POST", "/api/desktop/approve"),
    ("POST", "/api/desktop/question"),
    ("GET", "/api/desktop/needs-you"),
    ("POST", "/api/desktop/needs-you/answer"),
    ("POST", "/api/desktop/needs-you/done"),
    ("POST", "/api/desktop/needs-you/undo"),
    ("GET", "/api/desktop/mail"),
    ("GET", "/api/desktop/calendar"),
    ("POST", "/api/desktop/appearance"),
    ("POST", "/api/desktop/manager"),
    ("POST", "/api/desktop/manager/stop"),
    ("GET", "/api/desktop/manager/models"),
    ("POST", "/api/desktop/manager/model"),
    ("GET", "/api/named-managers"),
    ("POST", "/api/named-managers"),
    ("POST", "/api/named-managers/delete"),
    ("POST", "/api/named-managers/restore"),
    ("POST", "/api/named-managers/open"),
    ("POST", "/api/desktop/show"),
    ("GET", "/api/desktop/throttled-mode"),
    ("POST", "/api/desktop/throttled-mode"),
    ("GET", "/api/desktop/skills"),
    ("POST", "/api/desktop/skill"),
    ("GET", "/api/health"),
    ("GET", "/api/camera/stream"),
    ("GET", "/api/skills"),
    ("GET", "/api/agent/commands"),
    # stays on the PC: it can run a room skill (U49)
    ("POST", "/api/agent/command"),
    ("GET", "/api/agent/remove-check"),
    ("POST", "/api/agent/remove"),
    ("POST", "/api/agent/pin"),
    ("GET", "/api/agents/{agent}/subagents/{sub}/transcript"),
    ("GET", "/api/tools/switches"),
    ("POST", "/api/tools/switches"),
    ("GET", "/api/tools/{tool}/page"),
    ("POST", "/api/tools/{tool}/check"),
    ("POST", "/api/tools/{tool}/settings"),
    ("POST", "/api/tools/{tool}/chat"),
    ("POST", "/api/tools/analysis-chamber/cancel"),
    ("GET", "/api/tools/analysis-chamber/run"),
    ("POST", "/api/tools/mail-digest/run"),
    ("POST", "/api/tools/brief/ack"),
    ("GET", "/api/needs-you"),
    ("POST", "/api/needs-you/answer"),
    ("POST", "/api/needs-you/done"),
    ("POST", "/api/needs-you/snooze"),
    ("POST", "/api/needs-you/undo"),
    ("GET", "/api/scheduler/history"),
    ("POST", "/api/scheduler/preview"),
    ("POST", "/api/scheduler/save"),
    ("POST", "/api/scheduler/pause"),
    ("POST", "/api/scheduler/resume"),
    ("POST", "/api/scheduler/delete"),
    ("POST", "/api/scheduler/run"),
    ("POST", "/api/scheduler/test-run"),
    ("GET", "/api/scheduler/waits"),
    ("GET", "/api/scheduler/mail-accounts"),
    ("GET", "/api/scheduler/repos"),
    ("POST", "/api/scheduler/wait/cancel"),
    ("POST", "/api/scheduler/tool-action"),
    ("POST", "/api/scheduler/tool-set"),
    ("POST", "/api/scheduler/setup-task"),
    ("POST", "/api/scheduler/setup-task/set"),
    ("POST", "/api/scheduler/wait/edit"),
    ("GET", "/api/scheduler/commands"),
    ("POST", "/api/scheduler/commands"),
    ("GET", "/api/tools/browser/rules"),
    ("POST", "/api/tools/browser/rules"),
    ("POST", "/api/tools/browser/rules/test-pattern"),
    ("POST", "/api/tools/trading-desk/pause"),
    ("POST", "/api/tools/keyforge/open"),
    ("POST", "/api/tools/vault/add"),
    ("POST", "/api/tools/vault/edit"),
    ("POST", "/api/tools/vault/password"),
    ("POST", "/api/tools/vault/remove"),
    ("POST", "/api/tools/jobhunt/run"),
    ("POST", "/api/tools/jobhunt/stop"),
    ("GET", "/api/tools/jobhunt/run-settings"),
    ("POST", "/api/tools/jobhunt/run-settings"),
    ("POST", "/api/tools/jobhunt/notes"),
    ("POST", "/api/tools/jobhunt/notes/remove"),
    ("POST", "/api/tools/jobhunt/attachment"),
    ("GET", "/api/tools/jobhunt/questions"),
    ("POST", "/api/tools/jobhunt/questions/answer"),
    ("POST", "/api/tools/jobhunt/questions/skip"),
    ("GET", "/api/tools/audiohub/devices"),
    ("POST", "/api/tools/audiohub/preview"),
    ("GET", "/api/tools/{tool}/choices"),
    ("POST", "/api/skills/import"),
    ("GET", "/api/skills/pending"),
    ("POST", "/api/skills/discard"),
    ("POST", "/api/skills/review"),
    ("POST", "/api/skills/approve"),
    ("POST", "/api/skills/make"),
    ("POST", "/api/skills/make/stop"),
    ("GET", "/api/ui/prefs"),
    ("POST", "/api/ui/prefs"),
    ("POST", "/api/models"),
    ("GET", "/api/models/catalog"),
    ("POST", "/api/models/choices"),
    ("POST", "/api/models/check-local"),
    ("POST", "/api/models/ranking"),
    ("POST", "/api/models/pin"),
    ("POST", "/api/setup/run"),
    ("GET", "/api/setup/status"),
    ("POST", "/api/setup/status/refresh"),
    ("POST", "/api/setup/terminal"),
    ("GET", "/api/updates"),
    ("POST", "/api/updates/check"),
    ("POST", "/api/updates/apply"),
    ("POST", "/api/updates/undo"),
    ("GET", "/api/updates/prompt"),
    ("POST", "/api/local/login-key"),
    ("POST", "/api/local/phone"),
    ("POST", "/api/local/skills/propose"),
    ("GET", "/api/agent/models"),
    ("POST", "/api/agent/model"),
    ("POST", "/api/agent/subagent-model"),
}
# The rooms routes are pinned in rooms_table.py, each with the phone door's answer.
PINNED_REMOTE |= {route for route, answer in ROOMS_ON_PHONE.items() if answer == ON_PHONE}
PINNED_LOCAL_ONLY |= {route for route, answer in ROOMS_ON_PHONE.items() if answer == NOT_THERE}
PINNED_PHONE_ONLY = {
    ("POST", "/api/remote/pair"),
    ("POST", "/api/remote/login-key"),
    ("*", "/api/{tail}"),
}


async def test_route_sets_match_the_pinned_tables(console, phone):
    local_routes = route_names(build_app(console.services, console.state_dir / "dist"))
    assert REMOTE_ALLOWED == PINNED_REMOTE
    assert LOCAL_ONLY == PINNED_LOCAL_ONLY
    assert PHONE_ONLY == PINNED_PHONE_ONLY
    assert local_routes == PINNED_REMOTE | PINNED_LOCAL_ONLY
    assert route_names(phone.client.app) == PINNED_REMOTE | PINNED_PHONE_ONLY
