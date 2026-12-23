"""Which server is at the local address, and the model's files there."""

from claude_sessions.agents.local import EndpointDown, check_endpoint
from claude_sessions.agents.local.fetch import fetch_json
from claude_sessions.models.pins import llama_cpp, lm_studio, ollama
from claude_sessions.models.pins.found import CantCheck, Found


def locate(base_url: str, model_id: str) -> Found:
    """The model's files or digest; blocking, so call it off the event loop.

    Raises:
        CantCheck: The server is down, is a kind Signal can't check (vLLM and unknown
            ones), or the file can't be told.
        ModelRefused: The address isn't allowed.
    """
    url = check_endpoint(base_url)
    try:
        native = fetch_json(url, "/api/v0/models") or {}
        if isinstance(native.get("data"), list):
            return lm_studio.find(lm_studio.entry_of(url, model_id))
        if "version" in (fetch_json(url, "/api/version") or {}):
            return ollama.find(url, model_id)
        if "model_path" in (fetch_json(url, "/props") or {}):
            return llama_cpp.find(url)
    except (EndpointDown, OSError) as error:
        raise CantCheck() from error
    raise CantCheck()
