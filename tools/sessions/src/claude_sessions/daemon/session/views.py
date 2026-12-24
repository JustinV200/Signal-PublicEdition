"""The JSON shapes the daemon returns for an agent: a one-line summary, a tree node and full status.

Kept apart from ManagedSession so the wire format can change without touching
session logic. Costs are rounded for reading; times are local date-times.
"""

from collections.abc import Sequence
from typing import Any

from claude_sessions.daemon.session.errors import shown_error
from claude_sessions.daemon.session.hold import PICKED_WORDS, switch_view
from claude_sessions.daemon.session.managed import ManagedSession
from claude_sessions.daemon.session.queue import Sent
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.daemon.session.room_policy import name_is_room_text
from claude_sessions.models import (
    ModelRefused,
    Source,
    label,
    load_choices,
    parse_ref,
    source_of,
)
from claude_sessions.text import format_local_time

COST_DECIMALS = 4


def session_summary(session: ManagedSession) -> dict[str, Any]:
    """The fields list() shows for each agent.

    Args:
        session: Any managed session.

    Returns:
        id, role, name, parent, repo, state, liveness, Claude session id, the room mark,
        cost, last update and when it said it needs the owner.
    """
    record = session.record
    # Only on a private agent's, so every other reply stays as it was.
    private = {"is_private": True} if record.is_private else {}
    return {
        **private,
        "id": record.id,
        "role": record.role.value,
        "name": record.name or record.repo_name,
        "parent": record.parent,
        "repo": record.repo_name,
        "repo_path": record.repo_path,
        "state": record.state.value,
        "is_live": session.is_live,
        "claude_session_id": record.claude_session_id,
        "room_mark": room_mark_view(record),
        "name_is_room_text": name_is_room_text(record),
        "needs_owner_at": _local_or_none(record.needs_owner_at),
        "cost_usd": round(record.cost_usd, COST_DECIMALS),
        "updated_at": format_local_time(record.updated_at),
    }


def room_mark_view(record: SessionRecord) -> dict[str, Any] | None:
    """The mark as replies show it, or None for an unmarked agent. Ids only, no room name."""
    mark = record.room_mark
    if mark is None:
        return None
    return {
        "room": mark.room,
        "cause": mark.cause.value,
        "via": mark.via,
        "at": _local_or_none(mark.at),
    }


def _local_or_none(moment: float | None) -> str | None:
    """A local date-time string, or None when there is no moment."""
    return None if moment is None else format_local_time(moment)


def agent_node(
    session: ManagedSession, waits: Sequence[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """One agent as the tree shows it: the summary plus model, mode, work and context fields.

    Args:
        session: Any managed session.
        waits: Its open waits (daemon.waits views: what, since, next check), so the
            console can show them (spec 7.18); None leaves the field out (replies to
            ops that don't look the waits up).

    Returns:
        The summary, plus model, its source, its name in words, why it was picked,
        model_switch (a switch under way or just failed; see hold.switch_view), permission
        mode, pending approval, error,
        worktree, branch, ctx_pct, current task, compaction count, last handoff,
        reported progress_pct and next_step, the running turn's id, how many
        prompts wait for it, whether it waits for other agents to finish (waits_turn),
        pinned / pinned_at / last_interaction_at / last_message_at, unread, named (the
        setup it was made from, or None), and "waits" when given.
    """
    record = session.record
    node = {
        **session_summary(session),
        "model": record.model,
        "source": source_of(record.model).value,
        "model_label": model_label(record.model),
        "model_why": record.model_why,
        "moved_why": _moved_why(record),
        "model_switch": switch_view(session.hold, session.switch_note),
        "permission_mode": record.permission_mode,
        "pending_approval": session.pending_approval,
        "turn_id": session.turn_id,
        "queued_count": session.queued_count,
        "waits_turn": session.waits_turn,
        "error": shown_error(record),
        "worktree": record.worktree,
        "branch": record.branch,
        "scratch": record.scratch,
        "ctx_pct": record.ctx_pct,
        "current_task": record.current_task,
        "compaction_count": record.compaction_count,
        "last_handoff": record.last_handoff,
        "progress_pct": record.progress_pct,
        "next_step": record.next_step,
        "pinned": record.pinned_at is not None,
        "pinned_at": _local_or_none(record.pinned_at),
        "last_interaction_at": _local_or_none(record.last_interaction_at),
        "last_message_at": _local_or_none(record.last_message_at),
        "unread": record.unread,
        "named": record.named,
    }
    if waits is not None:
        node["waits"] = list(waits)
    if record.private is not None:
        node["waiting_for"] = record.private.waiting_for
        node["private_allow"] = list(record.private.allow)
    return node


def _moved_why(record: SessionRecord) -> str | None:
    """Why it was moved off a local model; None once the owner has picked a model since."""
    is_moved = record.work.moved_from and record.model_why != PICKED_WORDS
    return record.model_why if is_moved else None


def model_label(model: str | None) -> str | None:
    """The model in words; a name no source accepts (a hand-edited file) is shown as it is."""
    try:
        ref = parse_ref(model)
        # Only a local model can be marked abliterated, so others don't read the settings.
        is_local = ref.source is Source.LOCAL
        return label(ref, load_choices().abliterated.marked if is_local else ())
    except ModelRefused:
        return model


def session_status(
    session: ManagedSession, last_n: int, waits: Sequence[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Everything status() shows: the tree node plus creation time and the newest texts.

    Args:
        session: Any managed session.
        last_n: How many of the newest assistant texts to include (0 for none).
        waits: Its open waits, or None to leave them out (see agent_node).

    Returns:
        The status, with last_texts oldest first.
    """
    record = session.record
    return {
        **agent_node(session, waits),
        "created_at": format_local_time(record.created_at),
        "last_texts": record.last_texts[-last_n:] if last_n > 0 else [],
    }


def resumed_status(session: ManagedSession) -> dict[str, Any]:
    """sent_status for the prompt an agent was just resumed with: throttled mode may hold that
    turn back, and the prompt then waits last in the queue."""
    if session.waits_turn:
        return sent_status(session, Sent(session.last_queued_id, queued=True))
    return sent_status(session, Sent(session.turn_id, queued=False))


def sent_status(session: ManagedSession, sent: Sent) -> dict[str, Any]:
    """What send and stop_and_send return: the status plus the prompt's turn id and queued flag.

    Args:
        session: The session the prompt went to.
        sent: What the send did.

    Returns:
        session_status (no texts), with turn_id set to the prompt's and queued.
    """
    return {**session_status(session, 0), "turn_id": sent.turn_id, "queued": sent.queued}
