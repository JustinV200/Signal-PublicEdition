"""replace_commands: config.toml's text with a new `[commands]` section, checked before use.

tomllib only reads, so the section is written as text: from its `[commands]` header up to
the next table header (or the end) is swapped for the new one, or the section is added at
the end. The result is parsed again before anyone writes it, and refused unless its
`[commands]` is exactly the new list and every other setting is unchanged; so a section
this can't cleanly cut out (a sub-table, a multi-line string) never reaches the file.
"""

import json
import re
import tomllib

from signal_scheduler.commands.command_list import SECTION, CommandList, CommandListError

HEADER = re.compile(rf"^\[{SECTION}\]\s*(#.*)?$")
ANY_HEADER = re.compile(r"^\s*\[")
SECTION_COMMENT = (
    "# Tool commands items may run, by name. Change them on the page (Scheduler > Advanced >\n"
    "# Allowed commands), which asks on the desktop. An edit made anywhere else stops every\n"
    "# tool command until the list is approved there again.\n"
)


def replace_commands(text: str, commands: CommandList) -> str:
    """`text` with its `[commands]` section replaced by `commands`.

    Raises:
        CommandListError: The old text isn't valid TOML, or the result wouldn't read back
            as exactly `commands` with the rest unchanged.
    """
    before = _parse(text)
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if HEADER.match(line)), None)
    if start is None:
        kept_before, kept_after = lines, []
    else:
        end = next(
            (i for i in range(start + 1, len(lines)) if ANY_HEADER.match(lines[i])), len(lines)
        )
        kept_before, kept_after = lines[:start], lines[end:]
    head = "\n".join(kept_before).rstrip("\n")
    parts = [head + "\n\n" if head else "", render_section(commands)]
    if kept_after:
        parts.append("\n" + "\n".join(kept_after) + "\n")
    result = "".join(parts)
    after = _parse(result)
    others_same = {k: v for k, v in before.items() if k != SECTION} == {
        k: v for k, v in after.items() if k != SECTION
    }
    if after.get(SECTION) != commands or not others_same:
        raise CommandListError("config.toml's [commands] section can't be rewritten cleanly")
    return result


def render_section(commands: CommandList) -> str:
    """The `[commands]` section as TOML text.

    Entry names are bare keys and every argv word has no control characters
    (command_list's checks), so JSON's string quoting is valid TOML as it stands.
    """
    entries = "".join(
        f"{name} = [{', '.join(json.dumps(arg, ensure_ascii=False) for arg in argv)}]\n"
        for name, argv in commands.items()
    )
    return f"[{SECTION}]\n{SECTION_COMMENT}{entries}"


def _parse(text: str) -> dict:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise CommandListError(f"config.toml isn't valid TOML: {error}") from error
