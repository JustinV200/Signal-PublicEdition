"""ResubmitGuard: hold back a form resubmission while a history step runs.

Edge re-sends a POST without asking when a tab reloads, or goes back or
forward onto, a page a form submitted to (measured on headless Edge). That
resends whatever the form sent: a message, an order. An iframe's form is
re-sent the same way when the step goes through the iframe's history, or when
the step restores a page holding the iframe. While the guard is open, a POST
navigation in any frame of the tab is aborted with ERR_ABORTED, which leaves
the frame on the page it was on (a blocked-by-client error would show an error
page instead), and the guard notes it, so the caller can run the send rule and
step again with the guard off. Every other request falls through to the
context's request guard (session.request_guard).

A restored iframe's POST starts after the main page's domcontentloaded, so
once the step has landed the guard holds on until the load event
(hold_frames_until_load), but only POSTs from child frames with no URL yet: a
restored iframe sends its POST before it has a document. A POST from a frame
with a URL (a page, or about:blank when the page's own form is submitted into an
empty iframe) and the landed page's own main-frame POSTs go through.
If load doesn't come in time, the hold stays on the tab until it does,
the tab navigates, or the next history step takes over.

The guard isn't done with a held request until the browser reports it failed.
The abort lands after the call returns, and a retry started before then was hit
by it: it reported ERR_ABORTED although its POST went out, or had its own POST
cancelled.
"""

import asyncio
import logging
from types import TracebackType
from typing import ClassVar
from weakref import WeakKeyDictionary

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, Request, Route
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

logger = logging.getLogger(__name__)

ALL_URLS = "**/*"
# The abort code that cancels a navigation without committing an error page.
KEEP_PAGE_ABORT = "aborted"
# How long to wait for the browser to report an aborted request as failed.
ABORT_REPORT_TIMEOUT_MS = 2000


class ResubmitGuard:
    """An async context manager that aborts POST navigations in any frame of the tab.

    Attributes:
        blocked: Set once a held resubmission has been dealt with (awaitable).
        has_held_main: A main-frame POST was held back (the step didn't happen).
        is_too_slow: The browser never reported a held request as failed, so
            stepping again isn't safe.
    """

    # Guards left on a tab whose load event didn't come in time, for the next
    # step to remove: an approved retry must not be held by an earlier step's.
    _left_on: ClassVar[WeakKeyDictionary] = WeakKeyDictionary()

    def __init__(self, page: Page, *, is_active: bool = True) -> None:
        """Args: page: The tab. is_active: False lets every request through."""
        self._page = page
        self._is_active = is_active
        self.blocked = asyncio.Event()
        self.has_held_main = False
        self.is_too_slow = False
        self._was_blocked = False
        self._holds_main = True
        self._is_released = False
        self._stays = False
        self._pending = 0
        self._is_idle = asyncio.Event()
        self._is_idle.set()

    @property
    def was_blocked(self) -> bool:
        """True once a resubmission was held back."""
        return self._was_blocked

    async def __aenter__(self) -> "ResubmitGuard":
        """Take over from a guard left on the tab, then start routing its requests."""
        left = self._left_on.pop(self._page, None)
        # The new route goes on before the old one comes off: with neither, a frame
        # still being restored could send its POST in between.
        if self._is_active:
            await self._page.route(ALL_URLS, self._route)
        if left is not None:
            await left._unroute()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Wait for held requests to fail, then stop routing (unless the hold stays)."""
        await self._is_idle.wait()
        if self._stays and not self._is_released:
            self._left_on[self._page] = self
        else:
            await self._unroute()

    async def hold_frames_until_load(self, max_s: float) -> bool:
        """Hold only child frames with no URL from now on and wait for the page's load event.

        Args:
            max_s: The most to wait.

        Returns:
            False if load didn't come: child frames with no URL stay held after the guard closes.

        Raises:
            playwright.async_api.Error: If the tab closed.
        """
        self._holds_main = False
        if not self._is_active:
            return True
        try:
            await self._page.wait_for_load_state("load", timeout=max_s * 1000)
        except PlaywrightTimeoutError:
            self._stays = True
            self._page.once("load", self._release)
            return False
        return True

    def _release(self, _page: Page | None = None) -> None:
        self._is_released = True

    async def _unroute(self) -> None:
        if self._is_active and not self._page.is_closed():
            await self._page.unroute(ALL_URLS, self._route)

    async def _route(self, route: Route) -> None:
        request = route.request
        try:
            if not self._is_released and request.is_navigation_request():
                is_main = request.frame == self._page.main_frame
                is_restore = not is_main and request.frame.url == ""
                if request.method == "POST" and (self._holds_main or is_restore):
                    self.has_held_main = self.has_held_main or is_main
                    await self._hold_back(route)
                    return
                if is_main and not self._holds_main:
                    self._release()  # the landed page is left: its frames go with it
            await route.fallback()
        except PlaywrightError as error:
            # Usually the tab closed mid-request. Type only: messages can hold URLs.
            logger.debug("resubmit guard routing failed: %s", type(error).__name__)

    async def _hold_back(self, route: Route) -> None:
        """Abort a resubmission and wait until the browser reports it failed."""
        request = route.request
        self._was_blocked = True
        self._pending += 1
        self._is_idle.clear()
        try:
            async with self._page.expect_event(
                "requestfailed",
                lambda failed: _is_report_of(failed, request),
                timeout=ABORT_REPORT_TIMEOUT_MS,
            ):
                await route.abort(KEEP_PAGE_ABORT)
        except PlaywrightTimeoutError:
            self.is_too_slow = True
        finally:
            self._pending -= 1
            if not self._pending:
                self._is_idle.set()
            self.blocked.set()


def _is_report_of(failed: Request, request: Request) -> bool:
    return failed == request
