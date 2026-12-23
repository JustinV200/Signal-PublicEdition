"""Which running processes are provably a Signal task's. Pure functions over one snapshot.

No process is ended with its tree, so each one to end is proven by itself. A daemon is a chain:
uvw runs uv, which runs the venv's pythonw, which runs the base pythonw with the same
arguments and no Signal path at all. So a process counts when it runs a task's own command line,
or is the child of one that counts and was handed the same arguments.
"""

from dataclasses import dataclass

# Fewer shared arguments than this prove nothing ("mcp" could be anybody's).
MIN_PROOF_ARGS = 2
# A sessions daemon or console started by hand; `sessions shutdown` ends the first.
DAEMON_MARKERS = (
    "sessions serve",
    "claude_sessions serve",
    "signal_console serve",
    "console serve",
)


@dataclass(frozen=True)
class Process:
    pid: int
    parent: int
    exe: str
    command: str
    created: int  # Windows file time: with the pid it names one process, even after reuse


@dataclass(frozen=True)
class Action:
    """What a task runs: its program as a full path, and the arguments."""

    program: str
    arguments: str


def arguments_of(command: str) -> list[str]:
    """A command line's arguments without the program, quotes dropped."""
    command = command.strip()
    quoted = command.startswith('"')
    rest = command[1:].partition('"')[2] if quoted else command.partition(" ")[2]
    return rest.replace('"', "").split()


def members_of(processes: list[Process], actions: list[Action], repo_root: str) -> list[Process]:
    """The processes of these actions: the launchers, their chains, and orphans of a chain."""
    by_parent: dict[int, list[Process]] = {}
    for process in processes:
        by_parent.setdefault(process.parent, []).append(process)
    found = {
        p.pid: p for p in processes if any(_runs(p, a) or _orphan(p, a, repo_root) for a in actions)
    }
    queue = list(found.values())
    while queue:
        parent = queue.pop()
        for child in by_parent.get(parent.pid, ()):
            # A child older than its "parent" is a reused pid.
            if child.pid in found or child.created < parent.created:
                continue
            if _same_arguments(arguments_of(child.command), arguments_of(parent.command)):
                found[child.pid] = child
                queue.append(child)
    return list(found.values())


def ancestors_of(processes: list[Process], pid: int) -> list[Process]:
    """The parents of `pid`, nearest first, stopping where a link is dead or reused."""
    by_pid = {p.pid: p for p in processes}
    current = by_pid.get(pid)
    seen: set[int] = {pid}
    found: list[Process] = []
    while current is not None:
        parent = by_pid.get(current.parent)
        if parent is None or parent.pid in seen or parent.created > current.created:
            break
        seen.add(parent.pid)
        found.append(parent)
        current = parent
    return found


def runs_action(process: Process, actions: list[Action]) -> bool:
    """Whether the process runs one of these actions' own command lines."""
    return any(_runs(process, action) for action in actions)


def is_daemon(process: Process) -> bool:
    """Whether it is a sessions daemon or console, however it was started."""
    names = [t.replace("\\", "/").rsplit("/", 1)[-1] for t in process.command.lower().split()]
    line = " " + " ".join(n.strip('"').removesuffix(".exe") for n in names) + " "
    return any(f" {marker} " in line for marker in DAEMON_MARKERS)


def _runs(process: Process, action: Action) -> bool:
    """As setup's stop script matches: the same program, with the arguments in its line."""
    # An action with no arguments matches nothing, so no unrelated process of that program.
    if not action.arguments:
        return False
    return (
        process.exe.casefold() == action.program.casefold() and action.arguments in process.command
    )


def _orphan(process: Process, action: Action, repo_root: str) -> bool:
    """A Python of this checkout's venvs whose launcher is gone, with the action's arguments."""
    tools = repo_root.replace("/", "\\").rstrip("\\").casefold() + "\\tools\\"
    if not process.exe.replace("/", "\\").casefold().startswith(tools):
        return False
    return _same_arguments(arguments_of(process.command), action.arguments.replace('"', "").split())


def _same_arguments(child: list[str], parent: list[str]) -> bool:
    """Whether the child was handed the parent's last arguments, or all of them."""
    return len(child) >= MIN_PROOF_ARGS and parent[-len(child) :] == child
