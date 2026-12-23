"""create_manager: a new manager agent on a repo, run by main for one job.

The CLI runs in cwd when given, else in the repo. With writes_code set, a
new worktree and `mgr/` branch are made here first (repos.worktrees, plan
D4) and passed on in the AgentRequest, so the daemon's create path stays the
same; the CLI then runs in the worktree, and a cwd (which must be inside the
repo) is moved to the same folder inside the worktree, so the manager never
edits the main checkout; a moved cwd that resolves outside the worktree (a
committed link) is refused. With scratch set (plan D11) the worktree is on a
`scratch/` branch, the record keeps scratch, and it is never landed. Near a plan
limit the op refuses first, unless force is set (daemon.usage_guard). If the manager
can't be created, that fresh worktree is removed again. With kind "life" there is no
worktree: the manager works in the repo's life/ folder (the main checkout, where life/ is
edited live) and its first prompt starts with LIFE_JOB_NOTE.
"""

import asyncio
import dataclasses
import logging
from pathlib import Path
from typing import Any

from claude_sessions.ipc.ops.agent_args import MODEL, NAME, PERMISSION_MODE, path_arg
from claude_sessions.ipc.ops.agent_pick import PREFER, SIZE, WHY, choose_model
from claude_sessions.ipc.ops.agent_request import AgentRequest
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin

logger = logging.getLogger(__name__)

WRITES_CODE = ArgSpec("writes_code", bool, is_required=False)
# Skips the usage guard (daemon.usage_guard).
FORCE = ArgSpec("force", bool, is_required=False)
# A throwaway worktree on `scratch/<slug>` that never lands (plan D11); implies a worktree.
SCRATCH = ArgSpec("scratch", bool, is_required=False)
# "life": a job that only edits the repo's life/ notes, in the main checkout, no worktree.
KIND = ArgSpec("kind", str, is_required=False)
KIND_LIFE = "life"
LIFE_FOLDER = "life"
LIFE_JOB_NOTE = (
    "[Signal life job] You have no worktree: you work in the main checkout's life/ folder. "
    'Follow "Life jobs" in your role prompt.\n\n'
)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Create the manager, marked when its prompt's origin (or a marked main) says so."""
    origin, args = take_origin(args)
    return await create(ctx, args, ctx.manager.incoming_mark(origin, is_new=True))


async def create(
    ctx: OpContext, args: dict[str, Any], mark: Any, owner_request: str | None = None
) -> Any:
    """Create the manager (in a new worktree when writes_code); it connects in the background.

    Args:
        ctx: The daemon.
        args: create_manager's args without the origin ones.
        mark: The room mark it starts with, or None.
        owner_request: The owner_start request making it, or None.
    """
    # Imported here: these pull in the SDK, and clients load op specs without it.
    from claude_sessions.config import load_settings
    from claude_sessions.daemon.session import refuse_unlaunchable
    from claude_sessions.daemon.usage_guard import enforce_usage_guard
    from claude_sessions.repos.worktrees import create_worktree

    # A named model that can't be launched stops here, forced or not, before usage is polled or
    # a worktree is made; so does a picked one, below.
    if args.get(MODEL.name):
        refuse_unlaunchable(ctx.manager.adapter, args[MODEL.name])
    is_forced = args.get(FORCE.name, False)
    choice = await choose_model(ctx.manager, args, is_forced)
    refuse_unlaunchable(ctx.manager.adapter, choice.model)
    # Near a plan limit this refuses and warns main, unless the caller forces it (spec 7.1).
    if not is_forced:
        await enforce_usage_guard(ctx.manager, load_settings(), choice.model, choice.verdict)
    own_args = {WRITES_CODE.name, FORCE.name, SCRATCH.name, KIND.name, SIZE.name, PREFER.name}
    request = AgentRequest.from_args({k: v for k, v in args.items() if k not in own_args})
    request = dataclasses.replace(
        request, model=choice.model, why=choice.why, room_mark=mark, owner_request=owner_request
    )
    is_scratch = args.get(SCRATCH.name, False)
    kind = args.get(KIND.name)
    if kind is not None:
        has_worktree = args.get(WRITES_CODE.name, False) or is_scratch
        life_request = _life_request(request, kind, has_worktree, ctx.manager.repo_roots)
        return await ctx.manager.create_manager(life_request)
    if not (args.get(WRITES_CODE.name, False) or is_scratch):
        return await ctx.manager.create_manager(request)
    roots = ctx.manager.repo_roots
    cwd_in_repo = _cwd_in_repo(request, roots)
    # A WorktreeError here reaches the caller as a refusal (daemon/server.py _REFUSALS).
    worktree = await asyncio.to_thread(
        create_worktree, request.repo, request.name, roots, scratch=is_scratch
    )
    try:
        request = dataclasses.replace(
            request,
            cwd=_cwd_in_worktree(worktree.path, cwd_in_repo),
            worktree=str(worktree.path),
            branch=worktree.branch,
            scratch=is_scratch,
        )
        return await ctx.manager.create_manager(request)
    except Exception:
        await _discard(str(worktree.path), roots)
        raise


def _life_request(
    request: AgentRequest, kind: str, has_worktree: bool, roots: tuple[Path, ...]
) -> AgentRequest:
    """The request moved to the repo's life/ folder, with the life job note on its prompt.

    Raises:
        SessionError: kind isn't life, a worktree was also asked for, or the repo isn't inside
            the roots or has no life/ folder.
    """
    from claude_sessions.daemon import SessionError
    from claude_sessions.repos import RepoNotFoundError, require_inside_roots

    if kind != KIND_LIFE:
        raise SessionError(f"kind must be {KIND_LIFE}, or left out")
    if has_worktree:
        raise SessionError("kind life never has a worktree: leave writes_code and scratch off.")
    try:
        repo = require_inside_roots(request.repo, roots)
    except RepoNotFoundError as error:
        raise SessionError(str(error)) from error
    life = repo / LIFE_FOLDER
    if not life.is_dir():
        raise SessionError(f"{repo} has no {LIFE_FOLDER}/ folder.")
    return dataclasses.replace(request, cwd=str(life), prompt=LIFE_JOB_NOTE + request.prompt)


def _cwd_in_repo(request: AgentRequest, roots: tuple[Path, ...]) -> Path | None:
    """request.cwd relative to the repo, to move into the worktree; None when no cwd.

    Raises:
        SessionError: cwd or the repo isn't a folder inside the roots, or cwd is outside the repo.
    """
    from claude_sessions.daemon import SessionError
    from claude_sessions.repos import RepoNotFoundError, require_inside_roots

    if not request.cwd:
        return None
    try:
        repo = require_inside_roots(request.repo, roots)
        cwd = require_inside_roots(request.cwd, roots)
    except RepoNotFoundError as error:
        raise SessionError(str(error)) from error
    # Both are fully resolved (true case on Windows), so a plain path check is enough.
    if not cwd.is_relative_to(repo):
        raise SessionError(f"cwd {cwd} must be inside the repo {repo} when writes_code is set.")
    return cwd.relative_to(repo)


def _cwd_in_worktree(worktree: Path, cwd_in_repo: Path | None) -> str | None:
    """The cwd moved into the worktree; None when no cwd.

    Raises:
        SessionError: The moved cwd resolves outside the worktree (a committed
            symlink pointing elsewhere).
    """
    from claude_sessions.daemon import SessionError
    from claude_sessions.repos import is_within

    if cwd_in_repo is None:
        return None
    cwd = (worktree / cwd_in_repo).resolve()
    if not is_within(cwd, worktree.resolve()):
        raise SessionError(f"cwd {cwd} resolves outside the worktree {worktree}.")
    return str(worktree / cwd_in_repo)


async def _discard(worktree: str, roots: tuple[Path, ...]) -> None:
    """Remove a worktree no manager got; a failure is logged: the create error wins."""
    from claude_sessions.repos.worktrees import WorktreeError, remove_worktree

    try:
        await asyncio.to_thread(remove_worktree, worktree, roots)
    except WorktreeError:
        logger.exception("Couldn't remove the unused worktree %s", worktree)


OP = OpSpec(
    "create_manager",
    (
        path_arg("repo"),
        PROMPT,
        NAME,
        path_arg("cwd", is_required=False),
        MODEL,
        PERMISSION_MODE,
        WRITES_CODE,
        FORCE,
        SCRATCH,
        KIND,
        SIZE,
        PREFER,
        WHY,
        *ORIGIN_ARGS,
    ),
    handle,
)
