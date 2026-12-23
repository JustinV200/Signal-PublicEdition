"""The name and SKILL.md rules every import keeps, at import and again at Approve.

The CLI shows a skill command under SKILL.md's `name` and also answers to the folder's
name, so both must be the checked one. SKILL.md's frontmatter must be plain, with at
most one `name:` line (catalog.loose_name_reason), and the name itself must pass the
strict rule in `refuse_bad_name`, because Claude Code's reader and YAML can take another
name from a looser one. A rename rewrites the `name:` line so the file agrees with the
folder; the review shows the rewritten file, which is what Approve installs.
`refuse_more_than_a_skill` also refuses whatever Claude Code would load as something else.
"""

from __future__ import annotations

import re
from dataclasses import replace

from signal_console.skills.catalog import SKILL_FILE
from signal_console.skills.imports.limits import ImportRefused, NameClash
from signal_console.skills.imports.snapshot import SkillFile, Snapshot

# The frontmatter's one `name:` line (loose_name_reason refused every other spelling).
_NAME_LINE = re.compile(r"name:")
# A top-level key, which ends the value above it.
_NEXT_KEY = re.compile(r"[A-Za-z][\w-]*:", re.ASCII)
# Folder names Claude Code loads things from: `.claude-plugin` makes the whole skill a plugin
# whose hooks and servers start with every session; `.claude` can hold more skills and rules.
_LOADED_FOLDERS = frozenset({".claude-plugin", ".claude"})
# What a name may install as: a letter first and single hyphens, so it can't end the
# frontmatter (`---`) or be read as a number. Stricter than the catalog's NAME_PATTERN,
# which stays looser because skills already installed use it.
_INSTALL_NAME = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")
_RESERVED_NAMES = frozenset(
    {
        # Claude Code's own. `synced` holds the skills synced from claude.ai, so installing
        # over it would delete them.
        *("synced", "anthropic-skills"),
        # YAML reads these as true, false or null.
        *("true", "false", "null", "yes", "no", "on", "off", "y", "n"),
        # Windows device names, which can't be folders.
        *("con", "prn", "aux", "nul"),
        *(f"{port}{number}" for port in ("com", "lpt") for number in range(10)),
    }
)
MAX_NAME_CHARS = 64
MAX_SUGGESTED_CHARS = 50
# A run a suggested name turns into one hyphen.
_NOT_NAME_CHARS = re.compile(r"[^a-z0-9]+")


def refuse_bad_name(name: str) -> None:
    """Refuse a name that can't be installed, offering one that can.

    web/src/skills/panels/importModel.ts holds the same rule for the Rename field.

    Raises:
        NameClash: With `suggested_name(name)`, so the page shows its name field.
    """
    if len(name) > MAX_NAME_CHARS or not _INSTALL_NAME.fullmatch(name):
        words = (
            "This skill's name can't be installed: a name starts with a letter and holds a-z "
            "and 0-9, with single hyphens between them, up to 64 characters. Pick another name."
        )
    elif name in _RESERVED_NAMES:
        # Safe to quote: it passed the rule above.
        words = f"'{name}' is reserved by Claude Code, YAML or Windows. Pick another name."
    else:
        return
    raise NameClash(words, suggested_name(name), can_replace=False, is_taken=False)


def suggested_name(name: str) -> str:
    """A name the rule accepts, made from a refused one.

    Lowercased, every run of other characters one hyphen, `skill-` in front when it doesn't
    start with a letter or is reserved, at most 50 characters (room for the page or the
    owner to add to it), and `skill` when nothing is left.
    """
    words = _NOT_NAME_CHARS.sub("-", name.lower()).strip("-")
    if not words:
        return "skill"
    if not words[0].isalpha() or words in _RESERVED_NAMES:
        words = f"skill-{words}"
    return words[:MAX_SUGGESTED_CHARS].rstrip("-")


def refuse_more_than_a_skill(name: str, snapshot: Snapshot) -> None:
    """Refuse an import that would install as anything but the one skill `name`.

    Run at import and again at Approve, for every source.

    Args:
        name: The name it installs under.
        snapshot: The files as they would be installed (after any rename).

    Raises:
        NameClash: A name outside the strict rule or reserved.
        ImportRefused: A folder Claude Code loads by itself, or a SKILL.md that may give
            another name.
    """
    refuse_bad_name(name)
    for file in snapshot.files:
        for segment in file.path.split("/"):
            if segment.casefold() in _LOADED_FOLDERS:
                raise ImportRefused(
                    f"This has a '{segment}' folder, which Claude Code can load as more than a "
                    "skill (a plugin, for example, runs its own commands in every session). "
                    "Import a copy of the skill without that folder."
                )
    # Read from the raw text, after any rename: our parser strips quote marks and odd
    # spaces that Claude Code keeps as part of the name.
    if not _names_only(skill_text(snapshot), name):
        raise ImportRefused(
            f"SKILL.md doesn't name the skill just '{name}'. "
            "Its name: must be one line holding only the name."
        )


def _names_only(text: str, name: str) -> bool:
    """True when SKILL.md's frontmatter gives no other name than `name`.

    The `name:` line must hold nothing, or `name` bare or in one pair of quotes. YAML
    carries a value on past empty lines, so the first line after it that isn't empty must
    be the next key (a line that only looks blank isn't empty).

    Args:
        text: A SKILL.md that loose_name_reason accepted.
        name: The checked name.
    """
    lines = [line.removesuffix("\r") for line in text.lstrip("\ufeff").split("\n")]
    if lines[0] != "---":
        return True
    block = lines[1 : lines.index("---", 1)]
    at = next((i for i, line in enumerate(block) if _NAME_LINE.match(line)), None)
    if at is None:
        return True
    value = rf"""(?:[ \t]+(["']?){re.escape(name)}\1)?[ \t]*"""
    if not re.fullmatch("name:" + value, block[at]):
        return False
    after = next((line for line in block[at + 1 :] if line), None)
    return after is None or _NEXT_KEY.match(after) is not None


def skill_text(snapshot: Snapshot) -> str:
    """SKILL.md's text from the top of the skill.

    Raises:
        ImportRefused: No SKILL.md, or it isn't UTF-8 text (a NUL byte would make the
            review hide it as binary).
    """
    skill_file = snapshot.file(SKILL_FILE)
    if skill_file is None:
        raise ImportRefused(f"A skill needs a {SKILL_FILE} at the top of its folder.")
    if skill_file.is_binary or skill_file.text is None:
        raise ImportRefused(f"{SKILL_FILE} must be UTF-8 text, with no NUL bytes.")
    return skill_file.text


def renamed(snapshot: Snapshot, skill_text: str, name: str) -> Snapshot:
    """The snapshot with the frontmatter's `name:` line in SKILL.md set to `name`.

    loose_name_reason already refused any other spelling and a second key, so this is
    the only `name:` line. Lines under it can still continue the value, which
    refuse_more_than_a_skill catches. The CLI shows the command under this name. The
    block is found the same way parse_frontmatter finds it.
    """
    lines = skill_text.splitlines(keepends=True)
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            break
        if _NAME_LINE.match(line):
            ending = line[len(line.rstrip("\r\n")) :]
            lines[index] = f"name: {name}{ending}"
    new_text = "".join(lines)
    files = tuple(
        SkillFile(file.path, new_text.encode("utf-8")) if file.path == SKILL_FILE else file
        for file in snapshot.files
    )
    return replace(snapshot, files=files)
