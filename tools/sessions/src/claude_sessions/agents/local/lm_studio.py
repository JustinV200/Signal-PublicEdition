"""What LM Studio says about its models: GET /api/v0/models.

Only ever read: with just-in-time loading on, a chat or embedding request would load a model.
"""

from claude_sessions.agents.local.local_model import LocalModel, context_of

# "llm" and "vlm" can run an agent.
EMBEDDINGS = "embeddings"
TOOL_USE = "tool_use"
STATES = {"loaded": True, "not-loaded": False}


def lm_studio_models(listed: list[dict]) -> list[LocalModel]:
    """The listed entries without embedding models and ones known to have no tools."""
    return [model for entry in listed if (model := _model(entry)) is not None]


def _model(entry: dict) -> LocalModel | None:
    if entry.get("type") == EMBEDDINGS:
        return None
    capabilities = entry.get("capabilities")
    is_listed = isinstance(capabilities, list)
    if is_listed and TOOL_USE not in capabilities:
        return None
    state = entry.get("state")
    is_loaded = STATES.get(state) if isinstance(state, str) else None
    # A model that isn't loaded has no loaded length, only what it could hold.
    served = entry.get("loaded_context_length") if is_loaded else None
    file_format = entry.get("compatibility_type")
    return LocalModel(
        id=entry["id"],
        context=context_of(served, entry.get("max_context_length")),
        has_tools=is_listed,
        digest=None,
        format=file_format if isinstance(file_format, str) else None,
        is_loaded=is_loaded,
    )
