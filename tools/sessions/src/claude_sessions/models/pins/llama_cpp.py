"""Finding llama.cpp's file for a model: /props names it. One model per server only."""

from pathlib import Path

from claude_sessions.agents.local.fetch import fetch_json
from claude_sessions.models.pins.found import (
    CantCheck,
    Found,
    parts_of,
    projectors_of,
    require_gguf,
)


def find(base_url: str) -> Found:
    """
    Raises:
        CantCheck: The path isn't absolute or there, several models are served, or vision is
            on without exactly one projector beside the file.
    """
    served = (fetch_json(base_url, "/v1/models") or {}).get("data")
    props = fetch_json(base_url, "/props") or {}
    model_path = props.get("model_path")
    if not isinstance(served, list) or len(served) != 1:
        raise CantCheck()
    if not isinstance(model_path, str) or not Path(model_path).is_absolute():
        raise CantCheck()
    main = Path(model_path)
    require_gguf(main)
    files = parts_of(main)
    modalities = props.get("modalities")
    if isinstance(modalities, dict) and modalities.get("vision"):
        projectors = projectors_of(main.parent)
        if len(projectors) != 1:
            raise CantCheck()
        files += projectors
    names = tuple(file.name for file in files)
    return Found("llama_cpp", None, "gguf", main.parent, names, path=model_path)
