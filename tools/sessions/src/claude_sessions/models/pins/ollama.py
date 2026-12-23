"""What Ollama says a model is: its digest from /api/tags. Nothing is hashed here."""

from claude_sessions.agents.local.fetch import fetch_json
from claude_sessions.models.abliterated.settings import FORMATS
from claude_sessions.models.pins.found import CantCheck, Found

# "hf.co/<user>/<repo>:<tag>".
HUB_PREFIXES = ("hf.co/", "huggingface.co/")


def find(base_url: str, model_id: str) -> Found:
    """
    Raises:
        CantCheck: No digest, or a format Signal doesn't run.
    """
    listed = (fetch_json(base_url, "/api/tags") or {}).get("models")
    rows = (
        [e for e in listed or [] if isinstance(e, dict) and e.get("name") == model_id]
        if isinstance(listed, list)
        else []
    )
    if len(rows) != 1:
        raise CantCheck()
    details = rows[0].get("details")
    file_format = details.get("format") if isinstance(details, dict) else None
    digest = rows[0].get("digest")
    if not isinstance(digest, str) or not digest or file_format not in FORMATS:
        raise CantCheck()
    return Found("ollama", _uploader(model_id), file_format, digest=digest)


def _uploader(model_id: str) -> str | None:
    """The account in the name; a bare name has none, so the owner types it."""
    for prefix in HUB_PREFIXES:
        model_id = model_id.removeprefix(prefix)
    user, slash, _ = model_id.partition("/")
    return user if slash and "." not in user else None
