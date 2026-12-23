"""zerg CLI: check a unit graph, run the preflight, and manage unit worktrees.

    zerg.py check GRAPH
    zerg.py preflight GRAPH [--usage USAGE_JSON] [--auto]
    zerg.py worktrees GRAPH --base DIR --root DIR ID [ID ...]
    zerg.py collect GRAPH --unit ID --worktree DIR --snapshot SHA --into DIR
    zerg.py cleanup --base DIR --root DIR

Every command prints one JSON object. Used by .claude/skills/zerg/SKILL.md.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from model_ceiling import ceiling_file_for, read_ceiling
from preflight import build_preflight, usage_view
from unit_graph import GraphCheck, check_graph
from unit_worktrees import WorktreeError, collect, create_worktrees, remove_worktrees


def _load_graph(path: str) -> tuple[GraphCheck, Any]:
    """The checked graph plus the raw JSON (for its task text)."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return GraphCheck([f"can't read {path}: {error}"], [], []), None
    return check_graph(raw), raw


def _parser() -> argparse.ArgumentParser:
    """The command line: one sub-command per SKILL.md step."""
    parser = argparse.ArgumentParser(prog="zerg.py")
    sub = parser.add_subparsers(dest="command", required=True)
    cmds = {name: sub.add_parser(name) for name in ("check", "preflight", "worktrees", "collect")}
    for cmd in cmds.values():
        cmd.add_argument("graph")
    cmds["preflight"].add_argument("--usage")
    cmds["preflight"].add_argument("--auto", action="store_true")
    cmds["worktrees"].add_argument("ids", nargs="+")
    cmds["cleanup"] = sub.add_parser("cleanup")
    for name in ("worktrees", "cleanup"):
        cmds[name].add_argument("--base", required=True)
        cmds[name].add_argument("--root", required=True)
    for flag in ("--unit", "--worktree", "--snapshot", "--into"):
        cmds["collect"].add_argument(flag, required=True)
    return parser


def _usage(path: str | None) -> tuple[dict[str, Any] | None, list[str]]:
    """The usage view from a `usage check --json` file, plus a warning if it couldn't be read."""
    if not path:
        return None, []
    try:
        return usage_view(json.loads(Path(path).read_text(encoding="utf-8"))), []
    except (OSError, ValueError) as error:
        return None, [f"The usage reading couldn't be read: {error}."]


def _preflight(args: argparse.Namespace, check: GraphCheck) -> dict[str, Any]:
    """The preflight object, with the model ceiling read through this skill's copy."""
    usage, warnings = _usage(args.usage)
    ceiling = read_ceiling(ceiling_file_for(Path(__file__)))
    result = build_preflight(check, usage, ceiling, args.auto)
    result["warnings"] += warnings
    return result


def _unit(check: GraphCheck, uid: str) -> dict[str, Any] | None:
    """The unit with this id when it is a code unit, else None."""
    return next((u for u in check.units if u["id"] == uid and u["kind"] == "code"), None)


def _run(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    """Run one parsed command; returns (result, exit code)."""
    if args.command == "cleanup":
        return remove_worktrees(Path(args.base), Path(args.root)), 0
    check, raw = _load_graph(args.graph)
    if check.problems:
        return {"ok": False, "problems": check.problems}, 1
    if args.command == "check":
        task = raw.get("task", "") if isinstance(raw, dict) else ""
        return {"ok": True, "task": task, "units": len(check.units), "waves": check.waves}, 0
    if args.command == "preflight":
        return _preflight(args, check), 0
    if args.command == "worktrees":
        bad = next((i for i in args.ids if not _unit(check, i)), None)
        if bad:
            return {"ok": False, "error": f"{bad} isn't a code unit"}, 1
        return create_worktrees(Path(args.base), Path(args.root), args.ids), 0
    unit = _unit(check, args.unit)
    if not unit:
        return {"ok": False, "error": f"{args.unit} isn't a code unit"}, 1
    result = collect(unit["owns"], Path(args.worktree), args.snapshot, Path(args.into))
    return result, 0 if result["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    """Run the CLI; print the JSON result and return the exit code."""
    args = _parser().parse_args(argv)
    try:
        result, code = _run(args)
    except WorktreeError as error:
        result, code = {"ok": False, "error": str(error)}, 1
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
