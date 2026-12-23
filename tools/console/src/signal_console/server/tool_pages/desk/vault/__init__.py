"""The Vault page's provider (`PROVIDER`, found by tool page discovery) and its login actions.

The page shows names, ids, host origins, policy words, times and counts: never a username, hint,
password or any sealed field (see `store.py` and `audit.py`, which read only fixed keys). The
actions (add, edit, change password, remove) run `vault dialog`, which shows the vault's own
window: the page and the console never carry a username or password (see `requests.py`).
"""

from signal_console.server.tool_pages.desk.vault.dialogs import (
    DialogOutcome,
    VaultNoAnswer,
    dialog_argv,
    run_vault_dialog,
)
from signal_console.server.tool_pages.desk.vault.provider import PROVIDER
from signal_console.server.tool_pages.desk.vault.requests import check_id_body, check_login_body

__all__ = [
    "PROVIDER",
    "DialogOutcome",
    "VaultNoAnswer",
    "check_id_body",
    "check_login_body",
    "dialog_argv",
    "run_vault_dialog",
]
