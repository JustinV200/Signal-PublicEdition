"""Writing the pin settings a test needs, and pinning and checking through them."""

import json
from pathlib import Path

from claude_sessions.models import load_choices, parse_ref
from claude_sessions.models.pins import build_pin, verify

HERETIC = "example-heretic"


def use(model_settings: Path, url: str, pins: dict | None = None, **table) -> None:
    content = {
        "version": 1,
        "sources": {"local": True},
        "local": {"base_url": url},
        "abliterated": {"pins": pins or {}, **table},
    }
    model_settings.write_text(json.dumps(content))


async def pin(model_settings: Path, url: str, model: str = HERETIC, listed=("example",)) -> dict:
    use(model_settings, url)
    return await build_pin(parse_ref(f"local/{model}"), load_choices(), [*listed, model])


async def require(model_settings: Path, url: str, entry: dict, model: str = HERETIC) -> None:
    use(model_settings, url, {f"local/{model}": entry})
    await verify.require_pinned(parse_ref(f"local/{model}"), load_choices())
