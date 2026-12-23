"""Static serving: only files inside web/dist are served (traversal forms get index.html),
and the page carries the saved look."""

import pytest

INDEX = b"<!doctype html><title>console</title>"
APP_JS = b"console.log('app');"


@pytest.mark.parametrize(
    ("target", "served"),
    [
        ("/assets/app.js", APP_JS),
        ("/some/client/route", INDEX),
        ("/../secret.txt", INDEX),
        ("/%2e%2e/secret.txt", INDEX),
        ("/assets/..%2f..%2fsecret.txt", INDEX),
        ("/..%5csecret.txt", INDEX),
        ("/assets\\..\\..\\secret.txt", INDEX),
        ("/{secret_path}", INDEX),  # an absolute drive path
        ("//{secret_path}", INDEX),
        ("/index.html%00", INDEX),  # NUL used to reach resolve() and crash it
    ],
)
async def test_only_files_inside_dist_are_served(console, target, served):
    dist = console.state_dir / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_bytes(INDEX)
    (dist / "assets" / "app.js").write_bytes(APP_JS)
    secret = console.state_dir / "secret.txt"
    secret.write_bytes(b"outside dist")

    status, body = await console.raw_request("GET", target.format(secret_path=secret.as_posix()))

    assert (status, body) == (200, served)


PAGE = '<!doctype html>\n<html lang="en" data-theme="quiet-desk" data-contrast="off"><p>hi</p>'
DEFAULT_TAG = '<html data-theme="quiet-desk" data-contrast="off" lang="en">'


@pytest.mark.parametrize(
    ("saved", "html_tag"),
    [
        (
            '{"theme": "night-glass", "highContrast": true}',
            '<html data-theme="night-glass" data-contrast="high" lang="en">',
        ),
        (None, DEFAULT_TAG),  # no file
        ('{"theme": "nope"', DEFAULT_TAG),  # a bad file
    ],
)
async def test_page_carries_the_saved_look(console, saved, html_tag):
    # The first paint is the saved look, not Quiet Desk then a switch.
    (console.state_dir / "dist").mkdir()
    (console.state_dir / "dist" / "index.html").write_text(PAGE, encoding="utf-8")
    if saved is not None:
        (console.state_dir / "appearance.json").write_text(saved, encoding="utf-8")

    status, body = await console.raw_request("GET", "/some/client/route")

    assert status == 200
    page_head = PAGE[PAGE.index("<html") : PAGE.index("<p>")]
    assert body.decode() == PAGE.replace(page_head, html_tag)
