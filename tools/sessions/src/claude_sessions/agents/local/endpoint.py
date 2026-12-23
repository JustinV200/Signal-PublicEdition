"""The local model server: which addresses may be contacted, and the models one offers.

Only loopback is ever contacted. A model that forwards to a cloud is never returned.
"""

import asyncio
import re
from typing import NamedTuple

from claude_sessions.agents.local.fetch import UNREADABLE, EndpointDown, fetch_json
from claude_sessions.agents.local.lm_studio import lm_studio_models
from claude_sessions.agents.local.local_model import (
    LocalModel,
    context_of,
    entries,
    is_cloud,
    table,
)
from claude_sessions.agents.local.ollama import ollama_models
from claude_sessions.models import ModelRefused, parse_ref

# The whole address, matched exactly: no user, query, fragment or other spelling of a host.
ADDRESS = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?(?:/v1)?/?")
MAX_PORT = 65535
# Over all the requests of one listing, so a slow server can't hold the caller for minutes.
LIST_TIMEOUT_S = 10
BAD_ADDRESS = (
    "The local endpoint has to be http://127.0.0.1, http://[::1] or http://localhost, "
    "with a port and at most /v1 after it."
)


def check_endpoint(url: str) -> str:
    """url as "http://<host>:<port>", without /v1; localhost becomes 127.0.0.1.

    Raises:
        ModelRefused: It isn't plain http to this computer.
    """
    match = ADDRESS.fullmatch(url.strip())
    if match is None:
        raise ModelRefused(BAD_ADDRESS)
    host, port = match.groups()
    if port is not None and not 0 < int(port) <= MAX_PORT:
        raise ModelRefused(BAD_ADDRESS)
    host = "127.0.0.1" if host == "localhost" else host
    return f"http://{host}" if port is None else f"http://{host}:{int(port)}"


class Listing(NamedTuple):
    """One look at a server.

    Attributes:
        models: The models an agent could use.
        unnameable: Ids, as the server gave them, that no model string can hold.
        unreadable: Ids of models the server failed to describe.
        server: Its kind: "lm_studio", "ollama", "llama_cpp" or "unknown".
    """

    models: tuple[LocalModel, ...]
    unnameable: tuple[str, ...]
    unreadable: tuple[str, ...] = ()
    server: str = "unknown"


async def list_local(url: str) -> tuple[LocalModel, ...]:
    """The models at `url` an agent could use (see read_server)."""
    return (await read_server(url)).models


async def read_server(url: str) -> Listing:
    """What the server at `url` offers, and what had to be left out for its name.

    Raises:
        ModelRefused: The address isn't allowed; nothing was contacted.
        EndpointDown: The server is down, slow or broken.
    """
    base_url = check_endpoint(url)
    try:
        return await asyncio.wait_for(asyncio.to_thread(_list, base_url), LIST_TIMEOUT_S)
    except TimeoutError as error:
        address = base_url.removeprefix("http://")
        raise EndpointDown(f"The server at {address} didn't answer in time.") from error


def _list(base_url: str) -> Listing:
    """read_server's blocking half."""
    # LM Studio first: it answers 200 with an error to paths it lacks, and logs each one.
    native = table(fetch_json(base_url, "/api/v0/models")).get("data")
    if isinstance(native, list):
        listed, unnameable = _usable(entries(native))
        models = tuple(lm_studio_models(list(listed.values())))
        return Listing(models, unnameable, server="lm_studio")
    listed, unnameable = _listed(base_url)
    version = fetch_json(base_url, "/api/version")
    if version is not None and "version" in version:
        found, unreadable = ollama_models(base_url, list(listed))
        return Listing(tuple(found), unnameable, tuple(unreadable), server="ollama")
    # Only llama.cpp answers /props.
    props = _llama_props(base_url)
    context = context_of(table(table(props).get("default_generation_settings")).get("n_ctx"))
    models = tuple(LocalModel(model_id, context, False, None, None) for model_id in listed)
    return Listing(models, unnameable, server="unknown" if props is None else "llama_cpp")


def _listed(base_url: str) -> tuple[dict[str, dict], tuple[str, ...]]:
    """/v1/models by id (see _usable)."""
    reply = fetch_json(base_url, "/v1/models")
    # Ollama sends "data": null when it has no model.
    if reply is None or not isinstance(reply.get("data"), list | None):
        raise EndpointDown(UNREADABLE.format(base_url.removeprefix("http://")))
    return _usable(entries(reply.get("data")))


def _usable(listed: list[dict]) -> tuple[dict[str, dict], tuple[str, ...]]:
    """The listed models by id without cloud ones, and the ids left out for their name."""
    usable, unnameable = {}, []
    for entry in listed:
        model_id = entry.get("id")
        name = model_id if isinstance(model_id, str) else ""
        # An entry without an id names no model, so there is nothing to warn about.
        if not name or is_cloud(name, entry):
            continue
        if _is_usable_id(name):
            usable[name] = entry
        else:
            unnameable.append(name)
    return usable, tuple(unnameable)


def _is_usable_id(model_id: str) -> bool:
    """Whether "local/<id>" is a model string that reads back as this same id."""
    try:
        return parse_ref(f"local/{model_id}").model == model_id
    except ModelRefused:
        return False


def _llama_props(base_url: str) -> dict | None:
    """llama.cpp's /props; None for a server that doesn't answer it."""
    try:
        return fetch_json(base_url, "/props")
    except EndpointDown:
        return None  # Only the context size is lost, and the models are already listed.
