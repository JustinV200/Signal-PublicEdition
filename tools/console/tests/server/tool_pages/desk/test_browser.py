"""The Browser provider: the policy words from browser.toml, the check, downloads, the image."""

import json
import tomllib

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.desk.browser import PROVIDER, docker, rules
from signal_console.server.tool_pages.desk.browser.config import DEFAULTS

SHOW = ("browser-rules", "show", "--profile", "desktop")


def _shown(ok=True, words="config OK, 2 sites allowed"):
    """The `browser-rules show` JSON, cut down to what the provider reads."""
    check = {"ok": ok, "words": words, "fix": None if ok else "Fix it."}
    return json.dumps({"ok": True, "rules": {"allow": ["github.com"]}, "check": check})


OK = _shown()
BAD = _shown(ok=False, words="config problem: bad host")
NORMAL = """
[policy]
allow = ["github.com", "*.github.com"]
deny = ["*.doubleclick.net"]
[downloads]
folder = ".dl"
"""


@pytest.fixture
def cli(monkeypatch):
    PROVIDER._seen = None  # each test starts from a first read
    PROVIDER._cookie_modified = None
    return FakeCli(monkeypatch, rules, docker)


def _browser(ctx, config=None):
    folder = ctx.repo_root / "tools" / "browser"
    for name in (".dl", ".downloads"):  # the configured folder and the default one
        (folder / name).mkdir(parents=True, exist_ok=True)
        (folder / name / "Budget.xlsx").write_bytes(b"x" * 2048)
    if config is not None:
        (folder / "browser.toml").write_text(config, encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    ("show", "is_ok", "has_rules"),
    [
        ((0, OK), True, True),
        ((0, BAD), False, True),  # a config problem still has the in-force rules
        ((1, json.dumps({"ok": False, "words": "Couldn't read the rules"})), False, False),
        ((0, "not json"), False, False),
        ("timeout", False, False),
    ],
)
async def test_view_from_show(cli, ctx, show, is_ok, has_rules):
    if show == "timeout":
        cli.fail(SHOW, "browser-rules show didn't answer in 15 s")
    else:
        cli.answer(SHOW, show[1], code=show[0])
    _browser(ctx, NORMAL)
    view = await PROVIDER.view(ctx)

    assert view["check"]["ok"] is is_ok
    assert (view["rules"] is not None) is has_rules
    assert "policy" not in view and "gates" not in view
    assert view["downloads"]["total"] == 1  # the downloads list needs no rules
    assert view["cookies"] is None


async def test_a_write_is_not_hidden_behind_the_minute_cache(cli, ctx):
    cli.answer(SHOW, OK)
    _browser(ctx, NORMAL)
    await PROVIDER.view(ctx)
    await PROVIDER.view(ctx)
    assert cli.count(SHOW) == 1

    PROVIDER.invalidate_rules()
    await PROVIDER.view(ctx)

    assert cli.count(SHOW) == 2


async def test_downloads_and_cookies_write_activity_rows_after_the_baseline(cli, ctx, rows):
    cli.answer(SHOW, OK)
    folder = _browser(ctx, NORMAL)
    await PROVIDER.view(ctx)

    (folder / ".dl" / "new.pdf").write_bytes(b"y" * 1500)
    (folder / ".state").mkdir()
    (folder / ".state" / "cookies.bin").write_bytes(b"c")
    await PROVIDER.view(ctx)
    await PROVIDER.view(ctx)

    assert rows() == ["saved new.pdf (1.5 KB)", "saved cookies written on a clean close"]


def test_defaults_match_the_example_config():
    example = tomllib.loads((REPO_ROOT / "tools/browser/browser.example.toml").read_text("utf-8"))
    for section, keys in DEFAULTS.items():
        for key, default in keys.items():
            assert example[section][key] == default, f"[{section}] {key}"


@pytest.mark.parametrize(
    ("which", "answer", "image"),
    [
        (None, None, "no docker"),
        ("docker", (0, "2026-12-01T10:00:00Z\n", ""), "built"),
        ("docker", (1, "", "Error response: No such image: signal-browser:latest"), "not built"),
        ("docker", (1, "", "error during connect: open //./pipe/x"), "docker not running"),
        ("docker", "timeout", "unknown"),
    ],
)
async def test_docker_image_words(cli, monkeypatch, which, answer, image):
    monkeypatch.setattr(docker.shutil, "which", lambda _: which)
    if answer == "timeout":
        cli.fail(("{{.Created}}",), "docker image didn't answer in 4 s")
    elif answer:
        cli.answer(("{{.Created}}",), answer[1], code=answer[0], stderr=answer[2])

    assert (await docker.image_state())["image"] == image
