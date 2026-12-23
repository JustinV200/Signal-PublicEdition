"""Odd URLs and folder paths are refused in words, never with a bare error."""

from pathlib import Path

import pytest

from signal_console.skills.imports import ImportRefused, ImportRequest, import_folder, import_git


@pytest.mark.parametrize(
    "url",
    [
        "https://[x/demo.git",  # urlsplit raises on the bracket
        "https://a\u2100b/demo.git",  # and on a host that normalizes into a "/"
        "https://example.com/a\0b",
        "https://example.com/a\ud800",
        "https://example.com/a\u202eb",
        "https://example.com/" + "a" * 3000,
        "https://",
        "",
    ],
)
async def test_an_odd_url_is_refused_in_words(env, url):
    with pytest.raises(ImportRefused):
        await import_git(env.context(), url, ImportRequest())

    assert env.git_calls == []


@pytest.mark.parametrize(
    "path",
    ["a\0b", "a\ud800b", "a*?<>|b", "x" * 300, "y/" * 20000, "NUL", "gone", ""],
    ids=["nul", "surrogate", "wildcards", "long-name", "long-path", "device", "gone", "empty"],
)
async def test_an_odd_folder_path_is_refused_in_words(env, path):
    # Under the test's own folder, except the empty path, which is relative.
    folder = env.tmp / path if path else Path(path)

    with pytest.raises(ImportRefused):
        await import_folder(env.context(), folder, ImportRequest())
