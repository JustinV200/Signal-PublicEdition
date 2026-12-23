"""What Ollama says about its models: /api/tags, /api/show and /api/ps."""

from claude_sessions.agents.local.fetch import EndpointDown, fetch_json
from claude_sessions.agents.local.local_model import (
    LocalModel,
    context_of,
    entries,
    is_cloud,
    table,
)

CONTEXT_KEY_END = ".context_length"
TOOLS = "tools"


def ollama_models(base_url: str, ids: list[str]) -> tuple[list[LocalModel], list[str]]:
    """The details of `ids`, without cloud models and ones known to have no tools.

    Returns:
        The models, and the ids whose /api/show failed: each is left out by itself.

    Raises:
        EndpointDown: /api/tags or /api/ps failed (see fetch_json).
    """
    tags = _by_name(fetch_json(base_url, "/api/tags"))
    ps = fetch_json(base_url, "/api/ps")
    loaded = _by_name(ps)
    found, unreadable = [], []
    for model_id in ids:
        running = None if ps is None else loaded.get(model_id, {})
        try:
            model = _model(base_url, model_id, tags.get(model_id, {}), running)
        except EndpointDown:
            unreadable.append(model_id)  # The caller warns of it.
            continue
        if model is not None:
            found.append(model)
    return found, unreadable


def _by_name(reply: dict | None) -> dict[str, dict]:
    listed = entries(table(reply).get("models"))
    return {entry["name"]: entry for entry in listed if isinstance(entry.get("name"), str)}


def _model(base_url: str, model_id: str, tag: dict, running: dict | None) -> LocalModel | None:
    """One model, or None when it must not or can't be listed.

    Args:
        running: Its /api/ps entry, {} when not loaded, None when the server has no /api/ps.
    """
    if is_cloud(model_id, tag):
        return None
    show = fetch_json(base_url, "/api/show", {"model": model_id})
    # Gone since it was listed: with nothing said about it, it could be a cloud model.
    if show is None or is_cloud(model_id, show):
        return None
    capabilities = show.get("capabilities")
    is_listed = isinstance(capabilities, list)
    if is_listed and TOOLS not in capabilities:
        return None
    allowed = next(
        (v for k, v in table(show.get("model_info")).items() if k.endswith(CONTEXT_KEY_END)),
        None,
    )
    details = table(tag.get("details"))
    return LocalModel(
        id=model_id,
        # Ollama serves its own default, whatever the model allows: a loaded one says it.
        context=context_of((running or {}).get("context_length"), allowed),
        has_tools=is_listed,
        digest=tag.get("digest") if isinstance(tag.get("digest"), str) else None,
        format=details.get("format") if isinstance(details.get("format"), str) else None,
        is_loaded=None if running is None else bool(running),
    )
