"""test_show.py: tests for the chamber's page builder and live server.

Covers the security boundaries (transcript text can't escape its script block;
the transcript and the floor only answer requests carrying the run token and
the right Host; nothing else in the folder is served), the floor append the
council session reads back, a refused floor POST getting its status instead of
a connection reset, and the gallery's "Citizen <name>" label.

Run: uv run --no-project --with pytest python -m pytest .claude/skills/council/chamber
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from chamber_live import FLOOR_NAME, MAX_FLOOR_BYTES, TOKEN_HEADER, make_server
from chamber_page import TRANSCRIPT_NAME, build_page
from owner import citizen_label

TOKEN = "run-token-for-tests"
OTHER_HOST = "evil.example"
REMARK = b'{"text": "let me in"}'
# No proxies, so a system proxy setting can't swallow requests to 127.0.0.1.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@pytest.fixture
def live(tmp_path: Path) -> Iterator[tuple[Path, str]]:
    """A running chamber server over a folder holding a transcript: (folder, base url)."""
    (tmp_path / TRANSCRIPT_NAME).write_text("{}", encoding="utf-8")
    server = make_server(tmp_path, TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def send(url: str, token: str | None, host: str | None = None, body: bytes | None = None) -> int:
    """Send a GET (or a POST when `body` is given) and return the HTTP status."""
    request = urllib.request.Request(url, data=body, method="POST" if body else "GET")
    if token is not None:
        request.add_header(TOKEN_HEADER, token)
    if host is not None:
        request.add_header("Host", host)
    try:
        with OPENER.open(request, timeout=5) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


def test_transcript_text_cannot_break_out_of_its_script_block() -> None:
    hostile = "</script><script>alert(1)</script><!-- <script>"
    page = build_page({"question": hostile})
    assert "</script><script>alert(1)" not in page
    assert "<!-- <script>" not in page
    literal = page.split("const TRANSCRIPT = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(literal.replace("<\\/", "</")) == {"question": hostile}


@pytest.mark.parametrize(
    ("path", "token", "host", "body"),
    [
        ("/floor", None, None, REMARK),
        ("/floor", "", None, REMARK),
        ("/floor", "wrong", None, REMARK),
        ("/floor", TOKEN + "x", None, REMARK),
        ("/floor", TOKEN, OTHER_HOST, REMARK),
        ("/" + TRANSCRIPT_NAME, None, None, None),
        ("/" + TRANSCRIPT_NAME, TOKEN, OTHER_HOST, None),
    ],
)
def test_floor_and_transcript_refuse_a_missing_token_or_foreign_host(
    live: tuple[Path, str], path: str, token: str | None, host: str | None, body: bytes | None
) -> None:
    folder, base_url = live
    assert send(base_url + path, token, host, body) == 403
    assert not (folder / FLOOR_NAME).exists()


@pytest.mark.parametrize("path", ["/floor.jsonl", "/show.py", "/../" + TRANSCRIPT_NAME])
def test_no_other_file_is_served_even_with_the_token(live: tuple[Path, str], path: str) -> None:
    folder, base_url = live
    (folder / FLOOR_NAME).write_text("{}\n", encoding="utf-8")
    assert send(base_url + "/" + TRANSCRIPT_NAME, TOKEN) == 200
    assert send(base_url + path, TOKEN) == 404


def test_floor_appends_one_line_per_remark_and_caps_the_body(live: tuple[Path, str]) -> None:
    folder, base_url = live
    assert send(base_url + "/floor", TOKEN, body=json.dumps({"text": "first"}).encode()) == 200
    assert send(base_url + "/floor", TOKEN, body=json.dumps({"text": "second"}).encode()) == 200
    too_long = json.dumps({"text": "x" * MAX_FLOOR_BYTES}).encode()
    assert send(base_url + "/floor", TOKEN, body=too_long) == 413
    floor_text = (folder / FLOOR_NAME).read_text(encoding="utf-8")
    lines = [json.loads(line) for line in floor_text.splitlines()]
    assert [line["text"] for line in lines] == ["first", "second"]
    assert all(line["ts"] for line in lines)


@pytest.mark.parametrize(("token", "status"), [(TOKEN, 413), ("wrong", 403)])
def test_refused_post_gets_its_status_not_a_reset(
    live: tuple[Path, str], token: str, status: int
) -> None:
    # Regression: replying without reading the body reset the socket on Windows
    # (WinError 10053), so the client never saw the status.
    _, base_url = live
    too_long = json.dumps({"text": "x" * MAX_FLOOR_BYTES}).encode()
    for _ in range(20):
        assert send(base_url + "/floor", token, body=too_long) == status


@pytest.mark.parametrize(
    ("env_text", "label"),
    [
        ('OTHER=1\nSIGNAL_OWNER_NAME="Sam Example"\n', "Citizen Sam Example"),
        ("﻿SIGNAL_OWNER_NAME=Sam\r\n", "Citizen Sam"),
        ("SIGNAL_OWNER_NAME=\n", "Citizen"),
        (None, "Citizen"),
        ("SIGNAL_OWNER_NAME=</script><script>alert(1)\n", "Citizen </script><script>alert(1)"),
    ],
)
def test_citizen_label_comes_from_env_and_stays_inside_its_script_block(
    tmp_path: Path, env_text: str | None, label: str
) -> None:
    env_path = tmp_path / ".env"
    if env_text is not None:
        env_path.write_text(env_text, encoding="utf-8")
    assert citizen_label(env_path) == label
    page = build_page({}, citizen_name=label)
    assert "</script><script>alert(1)" not in page
    literal = page.split("const CITIZEN_NAME = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(literal.replace("<\\/", "</")) == label
