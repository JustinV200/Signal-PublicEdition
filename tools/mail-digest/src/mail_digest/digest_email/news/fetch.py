"""The limited download of the news feed: https only, size and total time capped.

NEWS_TIMEOUT_S is a limit on the whole download, redirects included. A socket timeout only
limits one wait, and a server that drips a byte at a time, or answers slowly at each hop of a
redirect chain, never trips it. So the whole download runs in a daemon thread and the caller
gives up after NEWS_TIMEOUT_S in total; the thread is left to finish on its own.
"""

import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from mail_digest.digest_email.news.story import https_link
from mail_digest.settings import NEWS_MAX_BYTES, NEWS_TIMEOUT_S

USER_AGENT = "Mozilla/5.0 (compatible; feed reader)"
READ_CHUNK_BYTES = 64 * 1024


class _HttpsOnlyRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to another https address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not https_link(newurl):
            raise urllib.error.URLError("the feed redirected to an address that isn't https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> bytes:
    """The feed's bytes: https only (also after redirects), NEWS_TIMEOUT_S in all, NEWS_MAX_BYTES.

    Raises ValueError for a URL that isn't https or a feed that's too big, TimeoutError when
    the whole download takes over NEWS_TIMEOUT_S, and urllib.error.URLError or OSError if the
    fetch fails.
    """
    if not https_link(url):
        raise ValueError("the feed address isn't https")
    return run_limited(read_all, url, NEWS_TIMEOUT_S)


def run_limited(read: Callable[[str], bytes], url: str, seconds: float) -> bytes:
    """read(url)'s result, or TimeoutError if it isn't done after `seconds` in all.

    read runs in a daemon thread; what it raises is raised here.
    """
    outcome: list = []

    def work() -> None:
        try:
            outcome.append((read(url), None))
        except BaseException as error:  # handed to the caller below, never lost
            outcome.append((b"", error))

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(seconds)
    if not outcome:
        raise TimeoutError(f"the feed took over {seconds:g} s")
    data, error = outcome[0]
    if error is not None:
        raise error
    return data


def read_all(url: str) -> bytes:
    """GET url (following https redirects) and read it, at most NEWS_MAX_BYTES.

    Raises ValueError if it's over the limit, and URLError or OSError if the fetch fails.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    opener = urllib.request.build_opener(_HttpsOnlyRedirects)
    deadline = time.monotonic() + NEWS_TIMEOUT_S
    with opener.open(request, timeout=NEWS_TIMEOUT_S) as response:
        chunks, size = [], 0
        while chunk := response.read(READ_CHUNK_BYTES):
            size += len(chunk)
            if size > NEWS_MAX_BYTES:
                raise ValueError("the feed is over the size limit")
            if time.monotonic() > deadline:
                raise TimeoutError("the feed took too long")
            chunks.append(chunk)
    return b"".join(chunks)
