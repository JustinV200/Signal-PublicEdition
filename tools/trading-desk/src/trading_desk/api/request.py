"""read_request: parse one HTTP/1.1 request off a stream, strictly, with size caps.

Copied from analysis-chamber's daemon/api/request.py and narrowed: only `GET` or `POST`
with no body (every route takes its input from the path). Anything malformed raises
BadRequest and the server closes the connection without a reply; a missing or wrong
token raises Unauthorized (401, then closed). Any web page can reach localhost (coding
rule 7), so nothing past the headers is read before the token is checked.
"""

import asyncio
import hmac
from dataclasses import dataclass
from urllib.parse import unquote

MAX_LINE_BYTES = 8 * 1024
MAX_HEADERS = 50
BEARER_PREFIX = "Bearer "
REQUEST_LINE_PARTS = 3  # method, path, version
METHODS = ("GET", "POST")


class BadRequest(Exception):
    """The request is malformed, too big or not what the desk client sends."""


class Unauthorized(Exception):
    """The bearer token is missing or wrong."""


@dataclass(frozen=True)
class Request:
    """A parsed request.

    Attributes:
        method: "GET" or "POST".
        segments: The path split on "/", each percent-decoded ("/books/a%20b/pause" ->
            ("books", "a b", "pause")), so book names may hold any character.
    """

    method: str
    segments: tuple[str, ...]


async def read_request(reader: asyncio.StreamReader, token: bytes) -> Request:
    """Read and parse one request, checking its token in constant time.

    Args:
        reader: The connection's stream.
        token: The daemon's token (ASCII bytes).

    Raises:
        BadRequest: Anything malformed, oversized, or carrying a body.
        Unauthorized: No or a wrong bearer token.
        asyncio.IncompleteReadError: The client hung up mid-request.
    """
    parts = (await _read_line(reader)).split(" ")
    if len(parts) != REQUEST_LINE_PARTS:
        raise BadRequest("malformed request line")
    method, path, version = parts
    if method not in METHODS or version != "HTTP/1.1" or not path.startswith("/"):
        raise BadRequest("not a GET/POST HTTP/1.1 request")
    headers = await _read_headers(reader)
    if headers.get("content-length", "0") != "0" or "transfer-encoding" in headers:
        raise BadRequest("requests carry no body")
    authorization = headers.get("authorization", "")
    given = authorization.removeprefix(BEARER_PREFIX).encode()
    if not authorization.startswith(BEARER_PREFIX) or not hmac.compare_digest(given, token):
        raise Unauthorized("missing or wrong bearer token")
    segments = tuple(unquote(part) for part in path.strip("/").split("/") if part)
    return Request(method, segments)


async def _read_line(reader: asyncio.StreamReader) -> str:
    """One CRLF-terminated ASCII line, without the CRLF."""
    try:
        raw = await reader.readuntil(b"\r\n")
    except asyncio.LimitOverrunError as error:
        raise BadRequest("line too long") from error
    if len(raw) > MAX_LINE_BYTES:
        raise BadRequest("line too long")
    try:
        return raw[:-2].decode("ascii")
    except UnicodeDecodeError as error:
        raise BadRequest("non-ASCII header") from error


async def _read_headers(reader: asyncio.StreamReader) -> dict[str, str]:
    """The headers up to the blank line, names lower-cased."""
    headers: dict[str, str] = {}
    for _ in range(MAX_HEADERS):
        line = await _read_line(reader)
        if not line:
            return headers
        name, separator, value = line.partition(":")
        if not separator:
            raise BadRequest("malformed header")
        headers[name.strip().lower()] = value.strip()
    raise BadRequest("too many headers")
