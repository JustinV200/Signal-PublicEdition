"""Make one with Claude, step two: watch the tree for the scratch manager's draft (plan D11).

After the frame goes to main, the console polls the sessions daemon's tree. The first
scratch manager that wasn't there before is the run's. When it reports 100%, its
`<worktree>/.signal-skill-draft/<name>/` goes through c02b's folder import (hashed,
quarantined: it lands in "Not approved") and the manager is removed, which deletes the
scratch worktree. A manager that vanishes first leaves nothing pending. When the import
is refused (a name clash, say) the manager is kept, so the draft isn't lost with it.
"""

import asyncio
import itertools
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_console.agents import DaemonClient, DaemonError
from signal_console.skills.imports import (
    ImportContext,
    ImportRefused,
    ImportRequest,
    import_folder,
    os_error_words,
)
from signal_console.skills.make.start import DRAFT_DIR

log = logging.getLogger(__name__)
FINISHED_PCT = 100
MAX_DRAFT_FOLDERS = 2
Node = dict[str, Any]


@dataclass(frozen=True)
class WatchTimings:
    """How often to look and how long to wait (tests pass short ones).

    Attributes:
        poll_s: Seconds between tree reads.
        start_s: How long main has to start the scratch manager. Long, because the frame
            queues behind main's current turn and the tree can't say when main took it.
        finish_s: How long the manager has to report 100% once it exists.
    """

    poll_s: float = 2.0
    start_s: float = 1800.0
    finish_s: float = 2700.0


@dataclass(frozen=True)
class MakeOutcome:
    """How a Make one run ended: `text` for the owner, `name` when a draft is now waiting."""

    text: str
    name: str | None = None


async def scratch_ids(daemon: DaemonClient) -> frozenset[str]:
    """The ids of every scratch manager in the tree now (taken before the frame is sent).

    Raises:
        DaemonError: The daemon is unreachable or refused.
    """
    return frozenset(m["id"] for m in await _scratch_managers(daemon))


async def watch_make(
    daemon: DaemonClient,
    context: ImportContext,
    known: frozenset[str],
    timings: WatchTimings = WatchTimings(),  # noqa: B008 (frozen, safe to share)
) -> MakeOutcome:
    """Follow the run's scratch manager to its draft, import it and remove the manager.

    Args:
        daemon: The sessions daemon client.
        context: The skill import context (skills/imports).
        known: Scratch manager ids that existed before the run (`scratch_ids`).
        timings: Poll interval and waits.

    Returns:
        What happened, in words. Never raises for a refusal or a lost daemon.
    """
    try:
        started = await _wait_for(daemon, timings.start_s, timings, lambda m: m["id"] not in known)
        if started is None:
            return MakeOutcome(
                "Main didn't start a scratch manager in time, so nothing is being watched. "
                "If one starts later its draft won't be imported automatically: remove it "
                "from the agent list, or Import its draft by hand."
            )
        agent = started["id"]

        def is_done(manager: Node) -> bool:
            return manager["id"] == agent and (manager.get("progress_pct") or 0) >= FINISHED_PCT

        done = await _wait_for(daemon, timings.finish_s, timings, is_done, gone_id=agent)
        if done is None:
            return MakeOutcome("The scratch manager stopped or ran out of time before it finished.")
        return await _import_and_remove(daemon, context, done)
    except DaemonError as error:
        return MakeOutcome(
            f"Lost the sessions daemon while making the skill: {error.public_text()}"
        )


async def _scratch_managers(daemon: DaemonClient) -> list[Node]:
    """The tree's scratch managers.

    Raises:
        DaemonError: The daemon is unreachable, or its tree has the wrong shape.
    """
    tree = await daemon.call("tree")
    managers = tree.get("managers") if isinstance(tree, dict) else None
    if not isinstance(managers, list):
        raise DaemonError("the sessions daemon sent no agent tree")
    return [m for m in managers if isinstance(m, dict) and m.get("scratch")]


async def _wait_for(
    daemon: DaemonClient,
    timeout_s: float,
    timings: WatchTimings,
    matches: Callable[[Node], bool],
    gone_id: str | None = None,
) -> Node | None:
    """The first scratch manager `matches`, or None on timeout or once `gone_id` leaves the tree."""
    clock = asyncio.get_running_loop().time
    deadline = clock() + timeout_s
    while True:
        managers = await _scratch_managers(daemon)
        found = next((m for m in managers if matches(m)), None)
        gone = gone_id is not None and all(m["id"] != gone_id for m in managers)
        if found is not None or gone or clock() >= deadline:
            return found
        await asyncio.sleep(timings.poll_s)


async def _import_and_remove(
    daemon: DaemonClient, context: ImportContext, node: Node
) -> MakeOutcome:
    """Import the manager's one draft folder, then remove the manager (and its worktree)."""
    worktree = node.get("worktree")
    draft = Path(worktree) / DRAFT_DIR if worktree else None
    folders = await asyncio.to_thread(_draft_folders, draft) if draft else []
    if len(folders) != 1:
        return _kept(f"Its draft wasn't left as one folder under {DRAFT_DIR}/.", node, draft)
    try:
        summary = await import_folder(context, folders[0], ImportRequest())
    except (ImportRefused, OSError) as error:
        # A system error's own text holds paths the draft's author chose.
        reason = f"{os_error_words(error)}." if isinstance(error, OSError) else str(error)
        return _kept(f"The draft was refused: {reason}", node, draft)
    name = summary["name"]
    try:
        removed = await daemon.call("remove_agent", {"id": node["id"]})
    except DaemonError as error:
        log.warning("Could not remove scratch manager %s: %s", node["id"], error)
        return MakeOutcome(
            f"Made '{name}', waiting under Not approved. The scratch manager is still there; "
            f"remove it from the agent list ({error.public_text()}).",
            name,
        )
    tree_info = removed.get("worktree") if isinstance(removed, dict) else None
    if isinstance(tree_info, dict) and tree_info.get("removed") is False:
        return MakeOutcome(
            f"Made '{name}', waiting under Not approved. The scratch worktree is still on "
            f"disk: {tree_info.get('reason') or 'no reason given'}.",
            name,
        )
    return MakeOutcome(f"Made '{name}'. It's under Not approved in Settings > Skills.", name)


def _kept(reason: str, node: Node, draft: Path | None) -> MakeOutcome:
    """No import: the manager stays, so a draft it holds isn't deleted with its worktree."""
    where = f" The draft is at {draft}." if draft else ""
    return MakeOutcome(
        f"{reason} Nothing was imported, and the scratch manager '{node.get('name')}' is "
        f"kept.{where} Import the draft by hand (under another name if it clashed), then "
        "remove the scratch manager from the agent list."
    )


def _draft_folders(draft: Path) -> list[Path]:
    """The real (not linked) folders directly under the draft folder, at most two.

    Two are enough to refuse (exactly one is taken), so a folder stuffed with entries
    isn't listed in full.
    """
    worktree = draft.parent
    if draft.is_symlink() or draft.is_junction() or not draft.is_dir():
        return []
    # A draft folder that resolves outside the worktree (a link higher up) isn't ours to read.
    if not draft.resolve().is_relative_to(worktree.resolve()):
        return []
    real = (
        child
        for child in draft.iterdir()
        if child.is_dir() and not child.is_symlink() and not child.is_junction()
    )
    return list(itertools.islice(real, MAX_DRAFT_FOLDERS))
