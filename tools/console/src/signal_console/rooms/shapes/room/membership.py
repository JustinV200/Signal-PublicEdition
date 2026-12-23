"""Whether we're in a room: the one place that judges it, from what three sources say.

Part of rooms/shapes/room. The sources are the room list's status (pending, member, removed,
ended), the /admin/view reply's `own_status` and the sync row's (member, pending, kicked,
out). Member is said only when the list and the view both say it (README.md).
"""

from typing import Any

from signal_console.rooms.shapes.fields import hex_or_none, obj, rows


def own_key(view: dict) -> str | None:
    """Our key, as an /admin/view reply names it."""
    return hex_or_none(obj(view.get("you")).get("key"))


def own_row(view: dict) -> dict[str, Any] | None:
    """Our member row in an /admin/view reply, or None."""
    own = own_key(view)
    return next((row for row in rows(view.get("members")) if own and row.get("key") == own), None)


def _view_word(view: dict) -> str | None:
    """The view's word, or None when it can't be relied on.

    `own_status` stays `member` in an ended room, so the word is then `ended`.
    """
    said, ended = view.get("own_status"), view.get("ended")
    if not isinstance(said, str) or not isinstance(ended, bool):
        return None
    if said == "member" and own_row(view) is None:
        return None
    return "ended" if ended and said != "kicked" else said


def own_words(listed: object, view: object, sync_row: object) -> tuple[Any, Any, Any]:
    """The three sources' words: the list's, the view's and the sync row's, None for no word.

    Args:
        listed: The room list entry's status, or None without a readable entry. The view's
            `index_status` then stands in: the daemon reads the same file.
        view: The /admin/view reply, or None.
        sync_row: This room's row of /sync/status, or None.
    """
    view = obj(view)
    if listed is None and isinstance(view.get("index_status"), str):
        listed = view["index_status"]
    return listed, _view_word(view), obj(sync_row).get("own_status")


def membership(listed: object, viewed: object, synced: object) -> str:
    """member, pending, removed, left, ended or unknown, from `own_words`."""
    said = [word for word in (listed, viewed, synced) if word is not None]
    if "kicked" in said:
        return "removed"
    if "removed" in said:
        return "left"
    if "ended" in said:
        return "ended"
    if listed == viewed == "member" and synced in ("member", None):
        return "member"
    is_joining = "pending" in said and all(word in ("member", "pending") for word in said)
    return "pending" if is_joining else "unknown"


def is_unsettled(listed: object, viewed: object, synced: object) -> bool:
    """Whether the verdict may change by itself in a moment, so it's worth reading again.

    That is unknown; pending while a source says member; and any other verdict while the view
    says member, as the list can be late after a reinstate or a voided end. The sync row's
    `member` doesn't count there: it stays in every ended room.
    """
    verdict = membership(listed, viewed, synced)
    if verdict == "member":
        return False
    is_mixed = verdict == "pending" and "member" in (listed, synced)
    return verdict == "unknown" or viewed == "member" or is_mixed
