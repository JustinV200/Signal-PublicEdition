"""The run_skill action: a framed skill request to main (phase 2 plan D7), never a raw `/name`.

The scheduler builds its own frame (tools stay standalone): the `[Signal schedule]` header
and standing-request line, then the console's D7 lines: the skill, its bound source path,
whether the name is unique, and the arguments as a JSON string. Main hands it to a
manager unchanged; the manager runs `/name` when it's unique, else follows SKILL.md at the
bound path. The scheduler binds the source at run time: the repo's `.claude/skills/<name>`
first, then the user's. A plugin skill ("plugin:skill") is namespaced, so it's framed
with no source and marked unique. An event's payload follows in the untrusted frame.
"""

import json
from pathlib import Path

from signal_scheduler.actions.prompt_main import STANDING_LINE, compose_header, send_to_main
from signal_scheduler.actions.runner import ActionError, RunContext, RunOutcome
from signal_scheduler.actions.untrusted import payload_lines
from signal_scheduler.paths import REPO_ROOT

SKILL_FILE = "SKILL.md"
PLUGIN_SEPARATOR = ":"
FRAME_INTRO = (
    "Framed skill request. Hand it to a manager unchanged, word for word; "
    "do not run it as a slash command yourself."
)


def skill_roots() -> list[Path]:
    """Where skills are looked up, in binding order: the repo's, then the user's."""
    return [REPO_ROOT / ".claude" / "skills", Path.home() / ".claude" / "skills"]


def find_sources(name: str) -> list[Path]:
    """Every skill folder called `name` with a SKILL.md, in binding order (no links).

    TODO: `unique` counts only these two folders, not `.claude/commands/` or plugin skills
    as the console's catalog (c02b, `skills/catalog/`) does, so a name that clashes with
    one of those is still marked unique; count the same sources as the catalog.
    TODO: `is_symlink()` doesn't see an NTFS junction, so a junctioned skill folder is
    bound like a real one; refuse junctions too (`os.path.isjunction`, Python 3.12).
    """
    found = []
    for root in skill_roots():
        folder = root / name
        if not folder.is_symlink() and (folder / SKILL_FILE).is_file():
            found.append(folder)
    return found


def compose_skill_frame(context: RunContext) -> str:
    """The message main gets: the header, the standing line, then the D7 lines.

    Raises:
        ActionError: No skill by that name in the repo's or the user's skills.
    """
    action = context.item["action"]
    name, args = action["name"], action.get("args", "")
    lines = [compose_header(context), STANDING_LINE, FRAME_INTRO, f"skill: {name}"]
    if PLUGIN_SEPARATOR in name:
        lines.append("unique: yes")
    else:
        sources = find_sources(name)
        if not sources:
            raise ActionError(f"there's no skill called {name} in the repo's or your skills")
        lines.append(f"source: {json.dumps(str(sources[0]), ensure_ascii=True)}")
        lines.append(f"unique: {'yes' if len(sources) == 1 else 'no'}")
    lines.append(f"arguments: {json.dumps(args, ensure_ascii=True)}")
    return "\n".join([*lines, *payload_lines(context.payload)])


def run_run_skill(context: RunContext) -> RunOutcome:
    """Send main the framed skill request (see send_to_main for errors)."""
    return send_to_main(context, compose_skill_frame(context))


RUNNERS = {"run_skill": run_run_skill}
