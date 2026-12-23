"""The server kinds support.openai_server.StandIn can pretend to be, beyond plain OpenAI."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ollama:
    """What the stand-in says when it pretends to be Ollama, by model id.

    Attributes:
        shows: /api/show replies; a model without one can call tools and allows 4096. None
            answers 404, and anything but a dict is a broken reply.
        tags: Extra fields of an /api/tags entry.
        loaded: context_length of the models /api/ps lists.
    """

    shows: Mapping[str, object] = field(default_factory=dict)
    tags: Mapping[str, dict] = field(default_factory=dict)
    loaded: Mapping[str, int] = field(default_factory=dict)

    def answer(self, path: str, body: dict | None, models: Sequence[str]) -> dict | None:
        """The reply to one of Ollama's own paths, or None for 404."""
        if path == "/api/version":
            return {"version": "0.0.0"}
        if path == "/api/tags":
            return {"models": [self._tag(model) for model in models]}
        if path == "/api/ps":
            return {"models": [{"name": m, "context_length": n} for m, n in self.loaded.items()]}
        if path == "/api/show" and body and body.get("model") in models:
            default = {
                "capabilities": ["completion", "tools"],
                "model_info": {"stand.context_length": 4096},
            }
            return self.shows.get(body["model"], default)
        return None

    def _tag(self, model: str) -> dict:
        tag = {"name": model, "digest": f"digest-{model}", "details": {"format": "gguf"}}
        return tag | self.tags.get(model, {})


@dataclass(frozen=True)
class LmStudio:
    """Pretends to be LM Studio, shaped like 2026-12's real replies.

    Attributes:
        fields: Extra fields of a model's /api/v0/models entry, by id. Without them it is a
            tool-using model that isn't loaded and holds 4096.
    """

    fields: Mapping[str, dict] = field(default_factory=dict)

    def answer(self, path: str, body: dict | None, models: Sequence[str]) -> dict:
        """The reply to any other path: LM Studio answers 200 with an error, never 404."""
        if path == "/api/v0/models":
            return {"object": "list", "data": [self._entry(model) for model in models]}
        return {"error": f"Unexpected endpoint or method. (GET {path})"}

    def _entry(self, model: str) -> dict:
        entry = {
            "id": model,
            "object": "model",
            "type": "llm",
            "compatibility_type": "gguf",
            "state": "not-loaded",
            "max_context_length": 4096,
            "capabilities": ["tool_use"],
        }
        return entry | self.fields.get(model, {})
