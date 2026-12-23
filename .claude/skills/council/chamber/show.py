"""show.py: opens the council chamber animation for one council folder.

Entry point of the chamber, run by the council skill (SKILL.md section 4):

    uv run --no-project python .claude/skills/council/chamber/show.py <folder>
        Static replay: bakes <folder>/transcript.json into <folder>/chamber.html
        and opens it.
    uv run --no-project python .claude/skills/council/chamber/show.py <folder> --live
        Serves the page on 127.0.0.1 while the council runs. The page follows
        transcript.json and posts the owner's remarks to floor.jsonl. Ctrl+C stops it.

Run from the repo root. The gallery shows "Citizen <name>" from SIGNAL_OWNER_NAME
in the repo's .env (owner.py), or plain "Citizen" when it isn't set.

Standard library only.
"""

from __future__ import annotations

import argparse
import secrets
import sys
import webbrowser
from pathlib import Path

from chamber_live import make_server
from chamber_page import ChamberError, build_page, read_transcript
from owner import citizen_label

PAGE_NAME = "chamber.html"
TOKEN_BYTES = 32


def show_static(folder: Path, should_open: bool) -> Path:
    """Write the self-contained replay page into `folder` and return its path.

    Raises ChamberError if the transcript is missing or broken.
    """
    page_path = folder / PAGE_NAME
    page = build_page(read_transcript(folder), citizen_name=citizen_label())
    page_path.write_text(page, encoding="utf-8")
    print(f"Chamber written to {page_path}", flush=True)
    if should_open:
        webbrowser.open(page_path.resolve().as_uri())
    return page_path


def show_live(folder: Path, should_open: bool) -> None:
    """Serve the live chamber for `folder` until Ctrl+C.

    Raises ChamberError if there is no readable transcript to start from.
    """
    read_transcript(folder)  # fail now, with a clear message, not in the browser
    server = make_server(folder, secrets.token_urlsafe(TOKEN_BYTES), citizen_label())
    url = f"http://{server.server_address[0]}:{server.server_address[1]}/"
    print(f"Council chamber live at {url} (Ctrl+C to stop)", flush=True)
    if should_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Chamber closed.", flush=True)
    finally:
        server.server_close()


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(description="Show a council in the animated chamber.")
    parser.add_argument("folder", type=Path, help="council folder holding transcript.json")
    parser.add_argument(
        "--live", action="store_true", help="serve a page that follows a running council"
    )
    parser.add_argument("--no-open", action="store_true", help="don't open the browser")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI. Returns the process exit code."""
    args = parse_args(argv)
    try:
        if not args.folder.is_dir():
            raise ChamberError(f"{args.folder} is not a folder")
        if args.live:
            show_live(args.folder, not args.no_open)
        else:
            show_static(args.folder, not args.no_open)
    except ChamberError as err:
        print(f"show.py: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
