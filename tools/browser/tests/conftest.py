"""Shared fixtures: the local web server and an ActionContext factory with fakes."""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
import pytest_asyncio
import signal_confirm
from signal_confirm import launcher
from support.browser_helpers import ALLOWED_HOST, headless_settings
from support.fakes import FakeConfirmer, FakeLoginFiller
from support.web_server import FixtureServer

from browser_tool.actions import ActionContext
from browser_tool.config import DownloadSettings, DuoSettings, GateSettings
from browser_tool.cookie_store import linux_key


@pytest.fixture(autouse=True)
def no_real_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test that reaches the real Allow/Deny dialog fails instead of popping it up."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("a real dialog was opened")

    monkeypatch.setattr(signal_confirm, "confirm", refuse)
    monkeypatch.setattr(signal_confirm, "confirm_async", refuse)
    # Also the child-process launchers, so no dialog process can start by another route.
    for name in ("run_child", "run_child_async", "run_child_output_async"):
        monkeypatch.setattr(launcher, name, refuse)


@pytest.fixture(autouse=True)
def no_real_cookie_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """On Linux the cookie key lives in tmp_path, never in the owner's home."""
    monkeypatch.setattr(linux_key, "default_key_path", lambda: tmp_path / "browser-cookies.key")


@pytest.fixture
def desktop_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """For a test that compares a failed fill exactly: with no DISPLAY, Linux adds a hint."""
    monkeypatch.setenv("DISPLAY", ":0")


ContextFactory = Callable[..., Awaitable[ActionContext]]


@pytest.fixture(scope="session")
def web() -> Iterator[FixtureServer]:
    """One fixture HTTP server for the whole test run."""
    server = FixtureServer()
    server.start()
    yield server
    server.stop()


@pytest.fixture
def fixture_server(web: FixtureServer) -> FixtureServer:
    """The shared server with its hit log cleared for this test."""
    web.hits.clear()
    web.posts.clear()
    return web


@pytest_asyncio.fixture
async def make_ctx(tmp_path: Path) -> AsyncIterator[ContextFactory]:
    """Build ActionContexts on headless Edge with a FakeConfirmer and FakeLoginFiller.

    Call as `await make_ctx(allow=(...), deny=(...), allow_all=True, answer=True, filler=...,
    duo=DuoSettings(...), gates=GateSettings(...), downloads=DownloadSettings(...))`.
    The default allowlist is just allowed.localhost. The hub token file is always
    inside tmp_path (see headless_settings), so the real hub is never reached.
    Every browser started this way is closed after the test.
    """
    created: list[ActionContext] = []

    async def factory(
        allow: tuple[str, ...] = (ALLOWED_HOST,),
        deny: tuple[str, ...] = (),
        allow_all: bool = False,
        answer: bool = False,
        filler: FakeLoginFiller | None = None,
        duo: DuoSettings | None = None,
        gates: GateSettings | None = None,
        downloads: DownloadSettings | None = None,
    ) -> ActionContext:
        settings = headless_settings(tmp_path, allow, deny, allow_all, duo)
        gates = gates or settings.gates
        settings = replace(settings, gates=gates, downloads=downloads or settings.downloads)
        ctx = ActionContext.create(settings, FakeConfirmer(answer), filler or FakeLoginFiller())
        created.append(ctx)
        return ctx

    yield factory
    for ctx in created:
        await ctx.session.close()
