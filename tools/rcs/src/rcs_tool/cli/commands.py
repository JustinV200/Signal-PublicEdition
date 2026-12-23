"""The `rcs` subcommands: pair, status, owner set-channel, the read mirror, notify, daemon, mcp.

Each handler takes the parsed arguments and returns an exit code. Reads print
the same framed text the MCP tools return.
"""

import argparse
import json
import os

from signal_brief import BriefPaths, local_now
from signal_jsonstate import StateFileError

from rcs_tool.archive import ArchiveReader
from rcs_tool.cli.check import check_summary
from rcs_tool.config import PINNED_GMCLI_SHA256, PINNED_GMCLI_VERSION, StatePaths, load_config
from rcs_tool.daemon import DaemonAlreadyRunningError, reset_watermark, run_daemon
from rcs_tool.engine import Engine
from rcs_tool.mcp_server import run_stdio_server
from rcs_tool.notify import OUTCOME_MESSAGES, Notifier, NotifyRequest
from rcs_tool.owner import set_channel
from rcs_tool.pairing import (
    DaemonRunningError,
    PairSteps,
    disk_encryption_state,
    is_owner_only,
    pair,
    restrict_store,
)
from rcs_tool.service import ReadService, daemon_running, status_report

PAIR_INTRO = (
    "A temporary browser window opens. Sign in with the Google account Google Messages uses on "
    "your phone (Device pairing), then tap the matching emoji on the phone."
)
if os.name == "nt":
    DISK_OFF = "BitLocker is off on this drive, so the saved Google session isn't encrypted."
    DISK_UNCONFIRMED = (
        "Couldn't confirm BitLocker protects this drive (state: {state}), so the saved Google "
        "session may not be encrypted."
    )
else:
    DISK_OFF = "This disk isn't encrypted with LUKS, so the saved Google session isn't encrypted."
    DISK_UNCONFIRMED = (
        "Couldn't confirm LUKS protects this disk (state: {state}), so the saved Google "
        "session may not be encrypted."
    )
ACL_OPEN = "The gmcli store isn't owner-only. Run `rcs pair` again to lock it down."
OTHER_ENGINE = "gmcli, a build of your own (engine.sha256 in rcs.toml)"
EXIT_ALREADY_RUNNING = 3
EXIT_LOCK_FAILED = 1


def engine_words(sha256: str) -> str:
    """The engine as the console's Advanced names it.

    Args:
        sha256: The configured `engine.sha256`.

    Returns:
        `gmcli v1.2.0` when it is the pinned build's hash; else OTHER_ENGINE, since rcs
        knows the version only of the build it pins.
    """
    if sha256 == PINNED_GMCLI_SHA256:
        return f"gmcli {PINNED_GMCLI_VERSION}"
    return OTHER_ENGINE


def pair_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Pair (or re-pair) with the phone, then print the status."""
    config = load_config(paths.config)
    steps = PairSteps(
        lock_store=restrict_store,
        reset_watermark=lambda: reset_watermark(paths, ArchiveReader(paths.database)),
        is_daemon_running=lambda: daemon_running(paths, local_now(), config.daemon.poll_interval_s),
    )
    try:
        if not steps.is_daemon_running():
            print(PAIR_INTRO, flush=True)
        exit_code = pair(Engine(config.engine, paths), paths, steps)
    except DaemonRunningError as error:
        print(error)
        return EXIT_ALREADY_RUNNING
    if exit_code != 0:
        print(f"Pairing didn't finish (gmcli exit {exit_code}). Any earlier pairing is untouched.")
        return exit_code
    return status_command(args, paths)


def status_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Print the status report plus the engine version and the at-rest checks (ACL, disk).

    With `--check` it prints only setup's one-line verdict (the at-rest checks don't change
    it and the disk check shells out) and exits 1 when not paired or the daemon is down.
    """
    config = load_config(paths.config)
    engine = Engine(config.engine, paths)
    report = status_report(engine, paths, config.daemon.poll_interval_s, local_now())
    if getattr(args, "check", False):  # pair_command calls this with its own arguments
        code, summary = check_summary(report)
        print(json.dumps(summary))
        return code
    report["engine"] = engine_words(config.engine.sha256)
    report["store_owner_only"] = is_owner_only(paths.store)
    # The key keeps its Windows name: the console reads it.
    report["bitlocker"] = disk_encryption_state(paths.state_dir)
    warnings = []
    if report["store_owner_only"] is False:
        warnings.append(ACL_OPEN)
    if report["bitlocker"] == "off":
        warnings.append(DISK_OFF)
    elif report["bitlocker"] != "on":
        warnings.append(DISK_UNCONFIRMED.format(state=report["bitlocker"]))
    report["warnings"] = warnings
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def owner_set_channel_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Make a self-chat the owner channel (refuses groups and anyone but the owner's numbers)."""
    config = load_config(paths.config)
    engine = Engine(config.engine, paths)
    set_channel(engine, paths, config.owner, args.conversation_id, local_now())
    print(f"Owner channel set to conversation {args.conversation_id}.")
    return 0


def conversations_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Print recent conversations (rcs_conversations)."""
    print(_reads(paths).conversations(args.limit, args.unread_only))
    return 0


def read_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Print one conversation's messages (rcs_read)."""
    print(_reads(paths).read(args.conversation_id, args.limit, args.before))
    return 0


def search_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Print search matches (rcs_search)."""
    print(_reads(paths).search(args.query, args.limit))
    return 0


def notify_command(args: argparse.Namespace, paths: StatePaths) -> int:
    """Text the owner an update (rcs_notify without reply); prints what happened to it.

    A refused text (approval wording) or bad input raises ValueError (exit 2).
    """
    config = load_config(paths.config)
    notifier = Notifier(Engine(config.engine, paths), paths, BriefPaths(), config)
    request = NotifyRequest(args.text, args.priority, args.source)
    print(OUTCOME_MESSAGES[notifier.notify(request, local_now())])
    return 0


def daemon_command(_args: argparse.Namespace, paths: StatePaths) -> int:
    """Run the daemon until interrupted; refuse if one is already running."""
    try:
        run_daemon(load_config(paths.config), paths, BriefPaths())
    except DaemonAlreadyRunningError:
        print("Another rcs daemon is already running.")
        return EXIT_ALREADY_RUNNING
    except StateFileError as error:
        print(f"Couldn't use the daemon's lock file: {error}")
        return EXIT_LOCK_FAILED
    return 0


def mcp_command(_args: argparse.Namespace, paths: StatePaths) -> int:
    """Serve the MCP tools on stdio."""
    run_stdio_server(paths)
    return 0


def _reads(paths: StatePaths) -> ReadService:
    return ReadService(Engine(load_config(paths.config).engine, paths), paths)
