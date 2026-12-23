"""Work out what to sync, rebuild and restart from the paths an update changed (spec 7.3).

Pure: paths in, a PostPlan out, so tests check the decisions without running anything.
"""

from dataclasses import dataclass, field

TOOLS_PREFIX = "tools/"
CONSOLE_TOOL = "console"
VOICE_TOOL = "audiohub"
CONSOLE_WEB_PREFIX = "tools/console/web/"
# A change to either file means the tool's virtual environment must be re-synced.
# Packages run as their own project (setup's `sync` targets); the rest sync with their tool.
OWN_VENV_PACKAGES = ("mcpshim", "confirm")
DEPENDENCY_FILES = ("pyproject.toml", "uv.lock")


@dataclass(frozen=True)
class PostPlan:
    """What an update needs after the merge.

    Attributes:
        sync_tools: `setup sync` names (tools/<name> folders and own-venv packages), the
            console left out.
        sync_console: The console's own dependencies changed; synced once it has stopped.
        build_web: Anything under tools/console/web changed: `npm ci` and a build.
        restart_voice: Voice (tools/audiohub) changed, so a running hub restarts.
        other_tools: Changed tools the console can't restart itself, for a "restart it" line.
    """

    sync_tools: list[str] = field(default_factory=list)
    sync_console: bool = False
    build_web: bool = False
    restart_voice: bool = False
    other_tools: list[str] = field(default_factory=list)


def plan_post_steps(changed_paths: list[str]) -> PostPlan:
    """The post-steps for an update that changed `changed_paths` (repo-relative, '/'-separated).

    shortcut: only a tool's own pyproject.toml/uv.lock triggers its sync; a change to a
    shared package's pyproject alone doesn't, which is fine while those changes also bump
    each user's uv.lock. Sync the dependents too if that stops holding.
    """
    changed_tools: set[str] = set()
    synced: set[str] = set()
    for path in changed_paths:
        parts = path.split("/")
        if _is_package_dependency(parts):
            synced.add(parts[1])
            continue
        if not path.startswith(TOOLS_PREFIX) or len(parts) < 3:
            continue
        tool = parts[1]
        changed_tools.add(tool)
        if len(parts) == 3 and parts[2] in DEPENDENCY_FILES:
            synced.add(tool)
    known = {CONSOLE_TOOL, VOICE_TOOL}
    return PostPlan(
        sync_tools=sorted(synced - {CONSOLE_TOOL}),
        sync_console=CONSOLE_TOOL in synced,
        build_web=any(path.startswith(CONSOLE_WEB_PREFIX) for path in changed_paths),
        restart_voice=VOICE_TOOL in changed_tools,
        other_tools=sorted(changed_tools - known),
    )


def _is_package_dependency(parts: list[str]) -> bool:
    """True for packages/<mcpshim|confirm>/pyproject.toml or uv.lock."""
    return (
        len(parts) == 3
        and parts[0] == "packages"
        and parts[1] in OWN_VENV_PACKAGES
        and parts[2] in DEPENDENCY_FILES
    )
