"""The model list: every source, whether it is on and installed, and its models.

Not part of claude_sessions.models' entry point: it uses agents, which import models.
"""

import asyncio
import time
from typing import NamedTuple
from urllib.parse import urlsplit

from claude_sessions.agents.local import (
    EndpointDown,
    Listing,
    LocalModel,
    check_endpoint,
    is_open_to_network,
    read_server,
)
from claude_sessions.agents.router import NOT_INSTALLED_WORDS
from claude_sessions.models import codex_limits
from claude_sessions.models.abliterated import is_abliterated
from claude_sessions.models.aliases import NAMES_NO_MODEL, ranked_as
from claude_sessions.models.picks import label
from claude_sessions.models.pins import checks
from claude_sessions.models.ref import ModelRef, ModelRefused, Source
from claude_sessions.models.rules import RuleInputs

# How long one look at the local server is reused. Settings are read fresh every time.
CACHE_S = 15
USES = ("main", "manager", "helper")
NO_MODELS = "The server at {} has no model Signal can use."
# The name is shown escaped: what makes it unusable may be invisible.
UNNAMEABLE = "The model {} isn't listed: Signal can't use its name."
UNREADABLE_MODEL = "The model {} isn't listed: the server didn't describe it."
SHOWN_NAME_CHARS = 80
OPEN_TO_NETWORK = "This model server is open to your network."
LM_STUDIO_FIX = " In LM Studio, turn off 'Serve on Local Network'."
NOT_SYNCED = "Run `uv sync` for tools/sessions, then restart the daemon."
SERVER_TITLES = {"lm_studio": "LM Studio", "ollama": "Ollama", "llama_cpp": "llama.cpp"}
UNKNOWN_SERVER_TITLE = "A model server"
ADDRESS_REFUSED = (
    "The address has to be on this PC: http://127.0.0.1, http://localhost or http://[::1], "
    "with a port."
)


class _Local(NamedTuple):
    models: tuple[LocalModel, ...]
    problem: str | None
    warnings: tuple[str, ...] = ()
    server: str | None = None


# By address as set: (when it was asked, what it said).
_seen: dict[str, tuple[float, _Local]] = {}


async def catalog(inputs: RuleInputs, adapters: object, *, is_fresh: bool = False) -> dict:
    """The sources and their models, as list_models returns them; never raises for a bad server.

    Args:
        inputs: The settings and the ranking.
        adapters: What runs the agents: the router, or one adapter standing in for Claude.
        is_fresh: Ask the server and the sign-in again, whatever was seen a moment ago.
    """
    local, is_signed_in, codex = await asyncio.gather(
        _ask_local(inputs.choices.local.base_url, is_fresh),
        _ask_sign_in(is_fresh),
        _ask_codex(inputs, adapters, is_fresh),
    )
    rows = [_source(source, inputs, adapters, local, codex) for source in Source]
    for row in rows:
        if row["source"] == Source.CLAUDE:
            row["is_signed_in"] = is_signed_in
    return {"sources": rows}


async def check_address(url: str) -> dict:
    """Whether a model server answers at `url`, asking only there and remembering nothing.

    Returns:
        {"check": {"state": "answers" | "silent" | "refused", "words", "server", "count"}}.
    """
    try:
        address = check_endpoint(url)
        if urlsplit(address).port is None:
            raise ModelRefused(ADDRESS_REFUSED)
    except ModelRefused:
        return _checked("refused", ADDRESS_REFUSED)
    try:
        listing = await read_server(url)
    except EndpointDown:
        return _checked("silent", f"Nothing answers at {address.removeprefix('http://')}.")
    count = len(listing.models)
    title = SERVER_TITLES.get(listing.server, UNKNOWN_SERVER_TITLE)
    words = f"{title} answers there with {count} model{'' if count == 1 else 's'}."
    return _checked("answers", words, listing.server, count)


def _checked(state: str, words: str, server: str | None = None, count: int = 0) -> dict:
    return {"check": {"state": state, "words": words, "server": server, "count": count}}


async def _ask_sign_in(is_fresh: bool) -> bool | None:
    # Imported here: agents.claude loads the SDK, and every op module loads this one.
    from claude_sessions.agents.claude import is_signed_in

    return await is_signed_in(is_fresh=is_fresh)


async def _ask_codex(inputs: RuleInputs, adapters: object, is_fresh: bool):
    """Codex's status (agents.codex.CodexStatus). None without asking while it is off, unless
    the owner pressed "Check again"; None too when nothing here runs it."""
    if not (inputs.choices.sources[Source.CODEX] or is_fresh):
        return None
    adapter_for = getattr(adapters, "adapter_for", None)
    if adapter_for is None or not _is_installed(adapters, Source.CODEX):
        return None
    status = getattr(adapter_for(ModelRef(Source.CODEX, None)), "status", None)
    return None if status is None else await status(is_fresh=is_fresh)


async def _ask_local(url: str, is_fresh: bool) -> _Local:
    """What the server at `url` offers, asked at most once per CACHE_S unless is_fresh."""
    seen = _seen.get(url)
    if not is_fresh and seen is not None and time.monotonic() - seen[0] < CACHE_S:
        return seen[1]
    try:
        address = check_endpoint(url).removeprefix("http://")
        listing = await read_server(url)
        warnings = _warnings(listing, await is_open_to_network(url))
        problem = None if listing.models else NO_MODELS.format(address)
        local = _Local(listing.models, problem, warnings, listing.server)
    except (ModelRefused, EndpointDown) as error:
        local = _Local((), str(error))
    _seen[url] = (time.monotonic(), local)
    return local


def _warnings(listing: Listing, is_open: bool) -> tuple[str, ...]:
    """What the owner should know about the server: exposure and models left out."""
    words = []
    if is_open:
        words.append(OPEN_TO_NETWORK + (LM_STUDIO_FIX if listing.server == "lm_studio" else ""))
    for sentence, names in (
        (UNNAMEABLE, listing.unnameable),
        (UNREADABLE_MODEL, listing.unreadable),
    ):
        words.extend(sentence.format(ascii(name)[:SHOWN_NAME_CHARS]) for name in names)
    return tuple(words)


def _claude_aliases() -> tuple[str, ...]:
    """The Claude model aliases.

    Imported here, not at the top: every op module is loaded by the daemon and every MCP
    server, so an install that hasn't synced since this dependency arrived would lose them all.

    Raises:
        ModelRefused: The package isn't installed.
    """
    try:
        from signal_modelchoice import MODEL_ALIASES
    except ImportError as error:
        raise ModelRefused(NOT_SYNCED) from error
    return MODEL_ALIASES


def _source(
    source: Source, inputs: RuleInputs, adapters: object, local: _Local, codex: object
) -> dict:
    """One source's row."""
    is_installed = _is_installed(adapters, source)
    problem, warnings, server, models = None, (), None, []
    is_signed_in, limits = None, []
    if source is Source.CLAUDE:
        models = [_model(ModelRef(source, a), inputs) for a in _claude_aliases()]
    elif source is Source.LOCAL:
        # "Can't run here" outlasts whatever the server says.
        problem = local.problem if is_installed else NOT_INSTALLED_WORDS[source]
        warnings, server = local.warnings, local.server
        models = [_local_model(m, inputs) for m in local.models]
    elif not is_installed:
        problem = NOT_INSTALLED_WORDS[source]
    elif source is Source.CODEX and codex is not None:
        problem, is_signed_in, limits = codex.problem, codex.is_signed_in, codex_limits.limits()
        models = [_model(ModelRef(source, m), inputs) for m in codex.models]
    return {
        "source": source.value,
        "is_on": inputs.choices.sources[source],
        "is_installed": is_installed,
        "is_signed_in": is_signed_in,
        "problem": problem,
        "warnings": list(warnings),
        "server": server,
        "limits": limits,
        "models": models,
    }


def _model(ref: ModelRef, inputs: RuleInputs) -> dict:
    ranking = inputs.ranking
    row = ranked_as(ref, ranking)
    if row is not None:
        tier, is_agent_ranked = ranking.tiers[row], row in ranking.agent_ranked
    else:
        # A name for no one model has no tier, whatever family its spelling suggests.
        tier = None if ref.model in NAMES_NO_MODEL else ranking.tier_of(ref)
        is_agent_ranked = False
    return {
        "ref": ref.stored,
        "label": label(ref, inputs.choices.abliterated.marked),
        "tier": tier,
        "is_agent_ranked": is_agent_ranked,
        "ranked_as": row,
        "uses": list(USES) if inputs.choices.sources[ref.source] else [],
    }


def _local_model(model: LocalModel, inputs: RuleInputs) -> dict:
    ref = ModelRef(Source.LOCAL, model.id)
    settings = inputs.choices.abliterated
    is_cut = is_abliterated(ref, settings.marked)
    return _model(ref, inputs) | {
        "is_loaded": model.is_loaded,
        "context": model.context,
        "is_abliterated": is_cut,
        "pin": checks.state(ref.stored, settings.pins.get(ref.stored)) if is_cut else None,
    }


def _is_installed(adapters: object, source: Source) -> bool:
    """Whether something here runs `source`."""
    adapter_for = getattr(adapters, "adapter_for", None)
    if adapter_for is None:
        return source is Source.CLAUDE
    try:
        adapter_for(ModelRef(source, None))
    except ModelRefused:
        return False
    return True
