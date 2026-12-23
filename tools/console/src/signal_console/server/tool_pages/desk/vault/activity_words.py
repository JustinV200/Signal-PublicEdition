"""The Vault page's activity row (kind, text) for each audit event.

Audit lines carry only an id and a result code; `names` maps an id to the store's name. A row
never holds more than that, so no secret can reach the activity log.
"""

from signal_console.server.tool_pages.desk.vault.audit import AuditEvent

FILLED = "filled"
DENIED = "denied"
# Results written by the vault's own login window and Allow dialogs, in short words.
SHORT = {
    "denied": "you denied it",
    "cancelled": "window cancelled",
    "timed_out": "window timed out",
    "locked": "didn't unlock",
    "exists": "id taken",
}
AGENT = "agent"


def _result_words(result: str) -> str:
    return "origin mismatch" if result == "origin_mismatch" else result.replace("_", " ")


def _fill_row(event: AuditEvent, name: str) -> tuple[str, str]:
    """(kind, text) for a fill event."""
    where = f" on {event.host}" if event.host else ""
    if event.result == FILLED and event.is_auto:
        return "filled", f"{name}{where} · without the dialog (policy never)"
    if event.result == FILLED:
        return "filled", f"{name}{where} · you allowed it"
    if event.result == DENIED:
        return "denied", f"{name}{where} · you denied it"
    return "refused", f"{name}: {_result_words(event.result)}{where}"


def _change_row(event: AuditEvent, name: str) -> tuple[str, str]:
    """(kind, text) for add, edit, password and remove events (ok or not)."""
    kind, done, text, failed = {
        "add": ("added", ("ok", "added"), f"added {name}", f"{name}: not added"),
        "edit": ("edited", ("edited",), f"{name} edited", f"{name}: not edited"),
        "password": (
            "password",
            ("password_changed",),
            f"{name} → password changed",
            f"{name}: password not changed",
        ),
        "remove": (
            "removed",
            ("ok", "removed"),
            f"removed {event.credential_id}",
            f"{name}: not removed",
        ),
    }[event.event]
    if event.result in done:
        by_agent = (
            " · Claude asked, you saved it" if event.event == "add" and event.via == AGENT else ""
        )
        return kind, text + by_agent
    short = SHORT.get(event.result, event.result.replace("_", " "))
    return "cancelled", f"{failed} ({short})"


def activity_row(event: AuditEvent, names: dict[str, str]) -> tuple[str, str]:
    """(kind, text) for any audit event; `<name>` is the store's name for the id, else the id."""
    name = names.get(event.credential_id, event.credential_id)
    if event.event == "fill":
        return _fill_row(event, name)
    if event.event == "init":
        return "init", "vault created"
    if event.event == "policy":
        return "policy", f"{name} → policy changed"
    return _change_row(event, name)
