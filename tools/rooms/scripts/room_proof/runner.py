"""Run live room-proof scenarios: `scenario_<name>.py` files, each against its own fresh installs.

A scenario defines INSTALLS (install names) and run(cluster) -> list of (passed, text) checks;
see README.md. This runner makes and starts the installs, runs the scenario, always stops and
deletes them, and prints a PASS/FAIL table. Exit 0 only when every check of every scenario passed.

  uv run --project tools/rooms --frozen python tools/rooms/scripts/room_proof/runner.py m3
  [--all] [--list] [--keep] [--relay-only] [--relay-url https://...] [--real-agent]
  [--remote b=user@host]   (that install runs on another PC; see ../remote/README.md)
"""

import argparse
import importlib.util
import sys
import tempfile
import traceback
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from installs import Check, Cluster, ProofOptions  # noqa: E402
from processes import kill_children_with_me  # noqa: E402
from proof_install import remove_tree  # noqa: E402
from remote.pipe import Pipe, ssh_command  # noqa: E402
from two_installs import CLEANUP_WAIT_S, EXIT_NO_SIDECAR, report  # noqa: E402

from signal_rooms.paths import find_sidecar  # noqa: E402
from signal_rooms.relays import RelayConfigError, validate_relays  # noqa: E402

EXIT_USAGE = 2
PREFIX = "scenario_"


def discover(folder: Path) -> dict[str, Path]:
    """The scenario files in `folder`, sorted, keyed by name without the `scenario_` prefix."""
    return {path.stem[len(PREFIX) :]: path for path in sorted(folder.glob(f"{PREFIX}*.py"))}


def run_scenario(path: Path, options: ProofOptions, root: Path) -> list[Check]:
    """Load one scenario, run it on fresh started installs, always clean up; all its checks."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    names, run = getattr(module, "INSTALLS", None), getattr(module, "run", None)
    if names is None or run is None:
        return [(False, f"{path.name} must define INSTALLS and run(cluster)")]
    # A scenario may ask for env vars of its own (e.g. EXTRA_ENV = {"SIGNAL_ROOMS_SYNC_OFF": "1"}).
    extra = getattr(module, "EXTRA_ENV", {})
    options = replace(options, extra_env={**options.extra_env, **extra})
    # A wrong name would run everything here and report it as a two-PC result.
    unused = sorted(set(options.remotes) - set(names))
    if unused:
        return [(False, f"--remote {', '.join(unused)}: not an install of {path.name}")]
    cluster = None
    checks: list[Check] = []
    try:
        cluster = Cluster.create(root, names, options)
        checks += cluster.start_all()
        if all(passed for passed, _ in checks):
            checks += run(cluster)
    except Exception as error:  # a broken scenario is a FAIL, not a crash
        traceback.print_exc()
        checks.append((False, f"scenario raised {type(error).__name__}: {error}"))
    finally:
        if cluster is not None:
            checks += cluster.close()
    return checks


def print_table(results: dict[str, list[Check]]) -> bool:
    """Print `scenario  passed/total  PASS|FAIL` rows; True when every scenario passed."""
    print(f"{'scenario':<16}{'passed':<10}result")
    for name, checks in results.items():
        passed = sum(ok for ok, _ in checks)
        verdict = "PASS" if passed == len(checks) else "FAIL"
        print(f"{name:<16}{f'{passed}/{len(checks)}':<10}{verdict}")
    return all(ok for checks in results.values() for ok, _ in checks)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """The command line (a usage error exits 2 through argparse)."""
    parser = argparse.ArgumentParser(description="Run live room-proof scenarios.")
    parser.add_argument("names", nargs="*", help="scenario names, e.g. m3")
    parser.add_argument("--all", action="store_true", help="run every scenario")
    parser.add_argument("--list", action="store_true", help="list the scenarios and exit")
    parser.add_argument("--keep", action="store_true", help="keep the temp folders")
    parser.add_argument("--relay-only", action="store_true", help="force every link via a relay")
    parser.add_argument("--relay-url", help="use this https relay instead of n0's public ones")
    parser.add_argument(
        "--real-agent", action="store_true", help="ask: the real Claude CLI on Haiku, not the stub"
    )
    parser.add_argument(
        "--remote",
        action="append",
        default=[],
        metavar="NAME=USER@HOST",
        help="run install NAME on that PC over ssh (options: SIGNAL_PROOF_SSH)",
    )
    args = parser.parse_args(argv)
    if any(not all(pair.partition("=")[::2]) for pair in args.remote):
        parser.error("--remote takes NAME=USER@HOST")
    if any(pair.partition("=")[2].startswith("-") for pair in args.remote):
        parser.error("--remote: a host can't start with '-'")
    if not (args.names or args.all or args.list):
        parser.error("give scenario names, --all or --list")
    return args


def main(argv: list[str] | None = None, scenarios_dir: Path | None = None) -> int:
    """Run the chosen scenarios and print results; the process exit code."""
    # Even a killed runner then takes its daemons with it, one still starting included.
    kill_children_with_me()
    args = parse_args(argv)
    found = discover(scenarios_dir or HERE)
    if args.list:
        print("\n".join(found) or "no scenarios")
        return 0
    chosen = list(found) if args.all else args.names
    unknown = [name for name in chosen if name not in found]
    if unknown:
        print(f"unknown scenario {', '.join(unknown)}; known: {', '.join(found)}")
        return EXIT_USAGE
    if args.relay_url:
        try:
            validate_relays("custom", [args.relay_url])
        except RelayConfigError as error:
            print(f"bad --relay-url: {error}")
            return EXIT_USAGE
    if find_sidecar() is None:
        print(
            "no sidecar binary: build it (tools/rooms/sidecar/README.md), put it in "
            "tools/rooms/bin/"
        )
        return EXIT_NO_SIDECAR
    options = ProofOptions(args.relay_only, args.relay_url, args.keep, real_agent=args.real_agent)
    root = Path(tempfile.mkdtemp(prefix="signal-rooms-room-proof-"))
    results: dict[str, list[Check]] = {}
    pipes: dict[str, Pipe] = {}  # one agent per destination, shared by its installs
    try:
        remotes = {}
        for pair in args.remote:
            install, _, destination = pair.partition("=")
            if destination not in pipes:
                pipes[destination] = Pipe(ssh_command(destination))
            remotes[install] = pipes[destination]
        options = replace(options, remotes=remotes)
        for name in chosen:
            results[name] = run_scenario(found[name], options, root / name)
            report(name, results[name])
    finally:
        for pipe in pipes.values():
            pipe.close()
        if not args.keep and not remove_tree(root, CLEANUP_WAIT_S):
            print(f"could not delete {root}; remove it by hand")
    all_passed = print_table(results)
    print("ALL PASS" if all_passed else "SOME CHECKS FAILED")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
