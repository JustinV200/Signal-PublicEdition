"""chamber_page.py: builds the self-contained council chamber page.

Reads the chamber.html shell, inlines the chamber's CSS, JS and artwork into
it, and fills the transcript, live-token and citizen-name slots. show.py writes
the result to a file for a static replay; chamber_live.py serves it for a live
council.
"""

from __future__ import annotations

import json
from pathlib import Path

CHAMBER_DIR = Path(__file__).resolve().parent
TRANSCRIPT_NAME = "transcript.json"

# Inlined in this order. Later CSS overrides earlier; JS files only define
# things until main.js, which runs last and starts the page.
CSS_FILES = (
    "css/layout.css",
    "css/panels.css",
    "css/cast.css",
    "css/effects.css",
    "css/drama.css",
    "css/court.css",
    "css/poses.css",
    "css/shout.css",
)
JS_FILES = (
    "js/dom.js",
    "js/data.js",
    "js/timeline/model.js",
    "js/timeline/scene.js",
    "js/timeline/play.js",
    "js/view/bots.js",
    "js/view/stage.js",
    "js/view/camera.js",
    "js/view/blip.js",
    "js/view/typewriter.js",
    "js/view/bubble.js",
    "js/view/board.js",
    "js/view/ruling.js",
    "js/view/drama/shout.js",
    "js/view/drama/burst.js",
    "js/view/overlays.js",
    "js/controls/controls.js",
    "js/controls/floor.js",
    "js/main.js",
)

# Slots in chamber.html. Each is a comment (or `null`) where it stands, so the
# shell also loads, empty, without being built.
CSS_SLOT = "/*__CHAMBER_CSS__*/"
JS_SLOT = "/*__CHAMBER_JS__*/"
ART_SLOTS = {
    "<!--__CHAMBER_BACKDROP__-->": "art/backdrop.html",
    "<!--__CHAMBER_CAST__-->": "art/cast.html",
}
TOKEN_SLOT = "/*__LIVE_TOKEN__*/null"
CITIZEN_SLOT = "/*__CITIZEN_NAME__*/null"
TRANSCRIPT_SLOT = "/*__TRANSCRIPT__*/null"


class ChamberError(Exception):
    """A problem the owner can fix: missing folder, missing or broken transcript."""


def read_transcript(folder: Path) -> dict:
    """Load `<folder>/transcript.json`.

    Raises ChamberError when the file is missing, isn't valid JSON, or isn't a
    JSON object.
    """
    path = folder / TRANSCRIPT_NAME
    try:
        transcript = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ChamberError(f"no {TRANSCRIPT_NAME} in {folder}") from None
    except (OSError, UnicodeDecodeError) as err:
        raise ChamberError(f"can't read {path}: {err}") from err
    except json.JSONDecodeError as err:
        raise ChamberError(f"{path} is not valid JSON: {err}") from err
    if not isinstance(transcript, dict):
        raise ChamberError(f"{path} must hold a JSON object")
    return transcript


def to_script_literal(value: object) -> str:
    """JSON-encode `value` so it is safe to paste inside an inline <script>.

    Transcript text is model- and user-written, so it may contain `</script>`
    or `<!--`, either of which would end or derail the script block. Both are
    escaped; the JS value is unchanged.
    """
    return json.dumps(value).replace("</", "<\\/").replace("<!--", "\\u003c!--")


def _join_assets(names: tuple[str, ...]) -> str:
    """Concatenate chamber asset files, each under a comment naming its source."""
    return "\n".join(
        f"/* {name} */\n{(CHAMBER_DIR / name).read_text(encoding='utf-8')}" for name in names
    )


def build_page(
    transcript: dict | None, live_token: str | None = None, citizen_name: str | None = None
) -> str:
    """Return the full chamber page as one HTML string.

    transcript: the council transcript to bake in, or None when the page will
        fetch it (live mode).
    live_token: the per-run token of the live server, or None for a static page.
    citizen_name: the gallery label ("Citizen <name>", owner.py), or None for the
        page's plain "Citizen". The page only ever sets it as text.
    """
    page = (CHAMBER_DIR / "chamber.html").read_text(encoding="utf-8")
    page = page.replace(CSS_SLOT, _join_assets(CSS_FILES), 1)
    page = page.replace(JS_SLOT, _join_assets(JS_FILES), 1)
    for slot, art_name in ART_SLOTS.items():
        page = page.replace(slot, (CHAMBER_DIR / art_name).read_text(encoding="utf-8"), 1)
    page = page.replace(TOKEN_SLOT, to_script_literal(live_token), 1)
    page = page.replace(CITIZEN_SLOT, to_script_literal(citizen_name), 1)
    # The transcript goes in last so nothing inside it is ever scanned for a slot.
    return page.replace(TRANSCRIPT_SLOT, to_script_literal(transcript), 1)
