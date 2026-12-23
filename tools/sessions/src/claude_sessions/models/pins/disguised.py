"""Refusing a model whose name says normal but whose file or digest is an abliterated one."""

import asyncio

from claude_sessions.agents.local import EndpointDown, check_endpoint
from claude_sessions.agents.local.fetch import fetch_json
from claude_sessions.models.abliterated import (
    AbliteratedSettings,
    has_telling_word,
    is_abliterated,
)
from claude_sessions.models.pins import lm_studio
from claude_sessions.models.pins.found import CantCheck
from claude_sessions.models.pins.locate import locate
from claude_sessions.models.ref import parse_ref

DISGUISED_WORDS = (
    "This is an abliterated file under a normal name. Give it a name with 'abliterated' in it."
)


async def refuse_disguised(url: str, model_id: str, settings: AbliteratedSettings) -> None:
    """Check a model that isn't abliterated by name or mark. What can't be read passes:
    a normal model needs no file, and the server's own trouble shows at launch.

    Raises:
        CantCheck: A file under this name has a telling word, is listed under an abliterated
            name or is pinned as one; or its digest is a pinned abliterated model's.
        ModelRefused: The address isn't allowed.
    """
    paths, keys, digest = await asyncio.to_thread(seen_as, url, model_id)
    pins = [
        pin
        for name, pin in settings.pins.items()
        if is_abliterated(parse_ref(name), settings.marked)
    ]
    # Only LM Studio's pinned paths start at the models folder, so only they name one file.
    pinned_paths = {pin.files[0].path for pin in pins if pin.server == "lm_studio"}
    if (
        any(map(has_telling_word, paths))
        or any(has_telling_word(key) or f"local/{key}" in settings.marked for key in keys)
        or paths & pinned_paths
        or (digest and digest in {pin.digest for pin in pins})
    ):
        raise CantCheck(DISGUISED_WORDS)


def seen_as(base_url: str, model_id: str) -> tuple[set[str], set[str], str]:
    """The file paths behind this name, the names those files are listed under, and the
    digest. Blocking.

    Raises:
        ModelRefused: The address isn't allowed.
    """
    url = check_endpoint(base_url)
    try:
        # LM Studio is asked `lms` directly: another file loaded under this name, or a row
        # that fails a check, must still be looked at.
        if isinstance((fetch_json(url, "/api/v0/models") or {}).get("data"), list):
            return *lm_studio.files_named(model_id), ""
        found = locate(url, model_id)
    except (CantCheck, EndpointDown, OSError):
        return set(), set(), ""
    return {found.path}, set(), found.digest
