"""History steps never send a form's POST again unasked, the page's iframes included."""

import pytest
from support.browser_helpers import ALLOWED_HOST

from browser_tool.actions import ActionError, back, forward, navigate, reload
from browser_tool.actions.navigation import history, resubmit_guard


async def _submit_frames(ctx, server, fixture: str) -> int:
    """Open `fixture` and submit the form in each of its iframes; the number of POSTs."""
    await navigate(ctx, server.url(ALLOWED_HOST, f"/{fixture}"))
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    for frame in page.frames[1:]:
        async with frame.expect_navigation():
            await frame.click("button")
    return len(server.posts)


@pytest.mark.asyncio
@pytest.mark.parametrize("fixture", ["post_frame.html", "post_frames.html", "post_frame_slow.html"])
async def test_back_to_a_page_with_a_posted_iframe_sends_nothing_again(
    make_ctx, fixture_server, fixture
):
    ctx = await make_ctx()
    sent = await _submit_frames(ctx, fixture_server, fixture)
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))

    result = await back(ctx)

    assert "went back to" in result and fixture in result  # one step, not two
    assert "wasn't re-sent" in result
    assert len(fixture_server.posts) == sent
    assert ctx.confirmer.requests == []


@pytest.mark.asyncio
async def test_forward_and_reload_never_resend_an_iframes_post_unasked(make_ctx, fixture_server):
    ctx = await make_ctx()
    sent = await _submit_frames(ctx, fixture_server, "post_frame.html")
    await reload(ctx)
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))
    await back(ctx)
    # Through the frame's own history and back again.
    for step in (back, forward, reload):
        try:
            await step(ctx)
        except ActionError as error:  # the owner said no
            assert "not done" in str(error)
    assert len(fixture_server.posts) == sent


@pytest.mark.asyncio
async def test_a_page_that_never_loads_keeps_holding_its_frames(
    make_ctx, fixture_server, monkeypatch
):
    ctx = await make_ctx()
    sent = await _submit_frames(ctx, fixture_server, "post_frame_late.html")
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))
    monkeypatch.setattr(history, "settle_max_s", lambda _ctx: 0.05)

    result = await back(ctx)

    assert "hadn't finished loading" in result
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    assert len(fixture_server.posts) == sent
    assert ctx.confirmer.requests == []


@pytest.mark.asyncio
async def test_a_leftover_hold_lets_a_click_in_a_frame_send(make_ctx, fixture_server, monkeypatch):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_frame_slow.html"))
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))
    monkeypatch.setattr(history, "settle_max_s", lambda _ctx: 0.05)
    assert "hadn't finished loading" in await back(ctx)

    frame = page.frames[1]
    async with frame.expect_navigation():
        await frame.click("button")

    assert page in resubmit_guard.ResubmitGuard._left_on  # the hold is still on the tab
    assert len(fixture_server.posts) == 1


@pytest.mark.asyncio
async def test_reload_loads_a_frame_that_submits_its_own_form(make_ctx, fixture_server):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_frame_auto.html"))
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    await page.frame_locator("iframe").get_by_text("posted").wait_for()

    result = await reload(ctx)

    await page.frame_locator("iframe").get_by_text("posted").wait_for()
    assert "wasn't re-sent" not in result
    assert len(fixture_server.posts) == 2  # once per load, both the page's own doing


@pytest.mark.asyncio
async def test_reload_lets_a_page_submit_itself_into_an_empty_frame(make_ctx, fixture_server):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_into_frame.html"))
    page = await ctx.session.current_page()
    await page.frame_locator("iframe").get_by_text("posted").wait_for()

    result = await reload(ctx)

    await page.frame_locator("iframe").get_by_text("posted").wait_for()
    assert "wasn't re-sent" not in result
    assert len(fixture_server.posts) == 2  # once per load, both the page's own doing


@pytest.mark.asyncio
async def test_a_leftover_hold_lets_a_click_send_into_an_empty_frame(
    make_ctx, fixture_server, monkeypatch
):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_target_slow.html"))
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))
    monkeypatch.setattr(history, "settle_max_s", lambda _ctx: 0.05)
    assert "hadn't finished loading" in await back(ctx)

    await page.click("button")
    await page.frame_locator("iframe").get_by_text("posted").wait_for(timeout=1000)

    assert page in resubmit_guard.ResubmitGuard._left_on  # the hold is still on the tab
    assert len(fixture_server.posts) == 1


@pytest.mark.asyncio
async def test_back_that_moves_only_an_outer_frame_is_one_step(make_ctx, fixture_server):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_nested.html"))
    page = await ctx.session.current_page()
    await page.wait_for_load_state("load")
    outer, inner = page.frames[1], page.frames[2]
    async with inner.expect_navigation():
        await inner.click("button")
    await outer.goto(fixture_server.url(ALLOWED_HOST, "/plain.html"))

    result = await back(ctx)

    assert "went back to" in result and "wasn't re-sent" in result
    assert page.frames[1].url.endswith("/post_frame.html")  # one step, not two
    assert (len(fixture_server.posts), ctx.confirmer.requests) == (1, [])


@pytest.mark.asyncio
async def test_an_unreported_frame_hold_after_landing_is_not_too_slow(
    make_ctx, fixture_server, monkeypatch
):
    ctx = await make_ctx()
    sent = await _submit_frames(ctx, fixture_server, "post_frame.html")
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/plain.html"))
    monkeypatch.setattr(resubmit_guard, "_is_report_of", lambda failed, request: False)
    monkeypatch.setattr(resubmit_guard, "ABORT_REPORT_TIMEOUT_MS", 200)

    result = await back(ctx)

    assert "went back to" in result and "wasn't re-sent" in result
    assert (len(fixture_server.posts), ctx.confirmer.requests) == (sent, [])


@pytest.mark.asyncio
async def test_a_new_guard_routes_before_it_removes_the_one_left_on_the_tab():
    calls = []

    class FakePage:
        def is_closed(self):
            return False

        async def route(self, url, handler):
            calls.append(("route", handler.__self__))

        async def unroute(self, url, handler):
            calls.append(("unroute", handler.__self__))

    page = FakePage()
    left, new = resubmit_guard.ResubmitGuard(page), resubmit_guard.ResubmitGuard(page)
    resubmit_guard.ResubmitGuard._left_on[page] = left

    await new.__aenter__()

    assert calls == [("route", new), ("unroute", left)]


@pytest.mark.asyncio
async def test_a_hold_the_browser_never_reports_asks_nothing_and_sends_nothing(
    make_ctx, fixture_server, monkeypatch
):
    ctx = await make_ctx()
    await navigate(ctx, fixture_server.url(ALLOWED_HOST, "/post_form.html"))
    page = await ctx.session.current_page()
    async with page.expect_navigation():
        await page.click("button")
    with monkeypatch.context() as slow:
        slow.setattr(resubmit_guard, "_is_report_of", lambda failed, request: False)
        slow.setattr(resubmit_guard, "ABORT_REPORT_TIMEOUT_MS", 200)
        with pytest.raises(ActionError, match="too slow"):
            await reload(ctx)
    assert (len(fixture_server.posts), ctx.confirmer.requests) == (1, [])

    ctx.confirmer.answer = True
    assert "reloaded" in await reload(ctx)
    assert (len(fixture_server.posts), len(ctx.confirmer.requests)) == (2, 1)
