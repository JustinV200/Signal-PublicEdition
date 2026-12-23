"""A model the local server offers, and the facts every kind of server is read for."""

from collections.abc import Mapping
from dataclasses import dataclass

UNKNOWN_CONTEXT = 8192
MAX_CONTEXT = 131072
# Ollama on localhost also forwards to cloud models, named like this.
CLOUD_SUFFIXES = (":cloud", "-cloud")
CLOUD_FIELDS = ("remote_host", "remote_model")


@dataclass(frozen=True)
class LocalModel:
    """One model of the local server.

    Attributes:
        id: Its name there.
        context: Tokens it can hold, at most MAX_CONTEXT; UNKNOWN_CONTEXT when unsaid. Don't
            size a request by it while is_loaded is False: for LM Studio it is then the
            model's maximum, but a model LM Studio loads because a request asked for it gets
            8192 on this PC.
        has_tools: The server says it can call tools; False when the server doesn't say.
        digest: The file's hash, when the server gives one.
        format: The file's format ("gguf"), when the server gives it.
        is_loaded: Whether it is in memory now; None when the server doesn't say.
    """

    id: str
    context: int
    has_tools: bool
    digest: str | None
    format: str | None
    is_loaded: bool | None = None


def is_cloud(model_id: str, *data: Mapping) -> bool:
    """Whether the name, or anything the server says about it, points to a cloud model."""
    if model_id.lower().endswith(CLOUD_SUFFIXES):
        return True
    return any(entry.get(key) for entry in data for key in CLOUD_FIELDS)


def context_of(*claims: object) -> int:
    """The first claim that is a positive whole number, capped; else UNKNOWN_CONTEXT."""
    for claim in claims:
        if type(claim) is int and claim > 0:
            return min(claim, MAX_CONTEXT)
    return UNKNOWN_CONTEXT


def table(value: object) -> dict:
    """value when it is a JSON object, else an empty one (a server's reply isn't trusted)."""
    return value if isinstance(value, dict) else {}


def entries(value: object) -> list[dict]:
    """The JSON objects in value when it is a list, else none."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
