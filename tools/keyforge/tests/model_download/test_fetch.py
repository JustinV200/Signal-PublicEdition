"""Tests for keyforge.model_download: a local fake server stands in for GitHub."""

import hashlib
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from keyforge.model_download import DownloadError, download_model, fetch
from keyforge.model_download.lock import download_lock
from keyforge.model_download.release import ModelFile

BODY = bytes(range(256)) * 4096  # 1 MiB
SMALL = b'{"mean": [0], "std": [1]}'


def _file(name: str, body: bytes, good: bool = True) -> ModelFile:
    digest = hashlib.sha256(body).hexdigest() if good else "0" * 64
    return ModelFile(name, len(body), digest)


class _Handler(BaseHTTPRequestHandler):
    """Serves /big.bin and /small.json; honours Range; can cut the first reply short."""

    bodies = {"/big.bin": BODY, "/small.json": SMALL}
    cut_first = False
    allow_range = True
    extra = b""  # appended to the body: a server sending too much
    range_start_offset = 0  # added to Content-Range's start: a server resuming in the wrong place

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        body = self.bodies.get(self.path)
        if body is None:
            self.send_error(404)
            return
        start = 0
        range_header = self.headers.get("Range")
        if range_header and self.allow_range:
            start = int(range_header.split("=")[1].rstrip("-"))
        body = body + type(self).extra
        self.send_response(206 if start else 200)
        if start:
            shown = start + type(self).range_start_offset
            self.send_header("Content-Range", f"bytes {shown}-{len(body) - 1}/{len(body)}")
        self.send_header("Content-Length", str(len(body) - start))
        self.end_headers()
        chunk = body[start:]
        if type(self).cut_first and self.path == "/big.bin":
            type(self).cut_first = False
            chunk = chunk[: len(chunk) // 2]
            self.wfile.write(chunk)
            self.wfile.flush()
            self.close_connection = True
            return
        self.wfile.write(chunk)


@pytest.fixture
def server():
    _Handler.cut_first, _Handler.allow_range = False, True
    _Handler.extra, _Handler.range_start_offset = b"", 0
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


GOOD = (_file("big.bin", BODY), _file("small.json", SMALL))


def _run(tmp_path: Path, url: str, files=GOOD, replace=False) -> list[str]:
    said: list[str] = []
    download_model(tmp_path, replace=replace, base_url=url, files=files, say=said.append)
    return said


def test_good_download_then_left_alone(tmp_path: Path, server: str) -> None:
    _run(tmp_path, server)
    assert (tmp_path / "big.bin").read_bytes() == BODY
    assert not list(tmp_path.glob("*.part"))
    assert "Nothing to download" in _run(tmp_path, server)[-1]


@pytest.mark.parametrize("allow_range", [True, False])
def test_broken_download_resumes_or_restarts(
    tmp_path: Path, server: str, allow_range: bool
) -> None:
    _Handler.cut_first, _Handler.allow_range = True, allow_range
    with pytest.raises(DownloadError):
        _run(tmp_path, server)
    assert not (tmp_path / "big.bin").exists()  # never half in place
    _run(tmp_path, server)
    assert (tmp_path / "big.bin").read_bytes() == BODY


def test_wrong_hash_is_refused_and_thrown_away(tmp_path: Path, server: str) -> None:
    bad = (_file("big.bin", BODY, good=False), GOOD[1])
    with pytest.raises(DownloadError, match="checksum is wrong"):
        _run(tmp_path, server, bad)
    assert not (tmp_path / "big.bin").exists() and not (tmp_path / "big.bin.part").exists()


def test_full_disk_stops_before_downloading(tmp_path: Path, server: str, monkeypatch) -> None:
    monkeypatch.setattr(fetch.shutil, "disk_usage", lambda _p: type("U", (), {"free": 10})())
    with pytest.raises(DownloadError, match="Not enough free disk space"):
        _run(tmp_path, server)
    assert not list(tmp_path.iterdir())


def test_own_model_is_never_replaced_without_flag(tmp_path: Path, server: str) -> None:
    (tmp_path / "big.bin").write_bytes(b"my own model")
    with pytest.raises(DownloadError, match="--replace"):
        _run(tmp_path, server)
    assert (tmp_path / "big.bin").read_bytes() == b"my own model"
    assert not (tmp_path / "small.json").exists()  # nothing was fetched either
    _run(tmp_path, server, replace=True)
    assert (tmp_path / "big.bin").read_bytes() == BODY


def test_no_network_says_so(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="Can't reach the download server"):
        _run(tmp_path, "http://127.0.0.1:9")


def test_too_many_bytes_are_refused(tmp_path: Path, server: str) -> None:
    _Handler.extra = b"x" * 5000
    with pytest.raises(DownloadError, match="more data than expected"):
        _run(tmp_path, server)
    assert not (tmp_path / "big.bin").exists() and not (tmp_path / "big.bin.part").exists()


def test_resume_at_the_wrong_offset_starts_over(tmp_path: Path, server: str) -> None:
    (tmp_path / "big.bin.part").write_bytes(BODY[:1000])
    _Handler.range_start_offset = 7  # the server claims it resumed somewhere else
    _run(tmp_path, server)
    assert (tmp_path / "big.bin").read_bytes() == BODY


def test_second_download_stops_while_one_is_running(tmp_path: Path, server: str) -> None:
    part = tmp_path / "big.bin.part"
    with download_lock(part), pytest.raises(DownloadError, match="already running"):
        _run(tmp_path, server)
    lock = tmp_path / "big.bin.part.lock"
    lock.write_bytes(b"")  # a crashed run's lock: old, so ignored
    os.utime(lock, (0, 0))
    _run(tmp_path, server)
    assert (tmp_path / "big.bin").read_bytes() == BODY and not lock.exists()


def test_keep_existing_leaves_an_own_model_as_done(tmp_path: Path, server: str) -> None:
    for name in ("big.bin", "small.json"):
        (tmp_path / name).write_bytes(b"mine")
    download_model(tmp_path, keep_existing=True, base_url=server, files=GOOD, say=lambda _: None)
    assert (tmp_path / "big.bin").read_bytes() == b"mine"
