"""What the private-mode tests share: a stand-in local server, switched on, and the one-click
start of a private job."""

import json
import uuid
from pathlib import Path
from typing import Any

from support.git_repos import make_repo

MODEL = "stand-in"
REF = f"local/{MODEL}"
CANARY = "PELICAN-7731"
PROMPT = f"Read my diary about {CANARY}"


def use_local(model_settings: Path, url: str) -> None:
    """Switch the local source on, pointed at `url`, beside Claude."""
    choices = {
        "version": 1,
        "sources": {"claude": True, "local": True},
        "local": {"base_url": url},
    }
    model_settings.write_text(json.dumps(choices))


def job_args(tmp_path: Path, **changes: Any) -> dict[str, Any]:
    """private_start's args, with a new request id and a repo made once."""
    repo = tmp_path / "Proj"
    if not repo.exists():
        make_repo(tmp_path, "Proj")
    args = {"request": uuid.uuid4().hex, "repo": str(repo), "prompt": PROMPT, "model": REF}
    return args | {"name": f"notes {CANARY}"} | changes
