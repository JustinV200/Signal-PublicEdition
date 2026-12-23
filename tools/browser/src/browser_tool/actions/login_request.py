"""The request_login tool: ask the owner to save a new login in the vault's own window.

The agent supplies only an id, a display name and a site origin. The vault opens
its own window where the owner types the username and password, then Windows
Hello unlocks the store; nothing secret passes through here, and there is no
password parameter. The agent can't choose "fill without asking" either. Inputs
are checked first so a bad call never reaches the vault. Nothing a vault returns
or raises is echoed: results go through safe_reason, and only an exception's
type is logged.
"""

import logging
import re

from browser_tool.actions.context import ActionContext
from browser_tool.actions.errors import ActionError
from browser_tool.credentials import VaultUnavailableError, format_add_result, linux_hint

logger = logging.getLogger(__name__)

# The vault's own id pattern (lowercase only, unlike the looser fill_login lookup).
NEW_CREDENTIAL_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
MAX_NAME_CHARS = 100
MAX_ORIGIN_CHARS = 300
ERROR_RESULT = "not added: error"


async def request_login(ctx: ActionContext, credential_id: str, name: str, origin: str) -> str:
    """Ask the owner to save a new login; return "added <id>: ..." or "not added: <reason>".

    The vault does the real origin check and answers "invalid" for a bad origin.

    Raises:
        ActionError: On a bad id, name or origin (the vault isn't asked).
    """
    name = name.strip()
    origin = origin.strip()
    if not NEW_CREDENTIAL_ID_RE.fullmatch(credential_id):
        raise ActionError("bad credential_id: lowercase a-z, 0-9, - and _")
    if not 1 <= len(name) <= MAX_NAME_CHARS or not name.isprintable():
        raise ActionError("bad name")
    if not 1 <= len(origin) <= MAX_ORIGIN_CHARS:
        raise ActionError("bad origin: use https://site")
    try:
        result = await ctx.filler.request_login_add(credential_id, name, origin)
    except VaultUnavailableError as error:
        return str(error)
    except Exception as error:  # noqa: BLE001 - vault errors may carry secrets; never echo
        logger.error("vault request_login_add raised %s", type(error).__name__)
        return ERROR_RESULT + linux_hint("error")
    text = format_add_result(result)
    if not result.ok:
        text += linux_hint(result.reason)
    logger.info("request_login %s: %s", credential_id, text)
    return text
