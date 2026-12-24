"""is_reader: whether a shell command only reads files in the agent's folder.

For local agents, whose every command is put to Signal's gate. Claude Code runs its own set
of read-only commands unasked, and Codex runs its commands in a sandbox. It gives them what
the Read tool has unasked: files of the folder that aren't secret. Only one plain command of
a known program passes, with options known not to write, run anything or follow links; any
doubt is a no, and the owner is asked. No git: it runs programs that a repo's settings name.
"""

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.agents.secret_paths import holds_secret, is_private_path, is_secret_path

# A bare word, or one wholly in quotes, holding nothing Bash would expand.
_TOKEN = re.compile(
    r"""(?P<bare>[A-Za-z0-9_./:=@%+,^-]+)|'(?P<single>[^'\x00-\x1f\x7f]*)'"""
    r"""|"(?P<double>[^"$`\\!\x00-\x1f\x7f]*)\""""
)
_NUMBER = re.compile(r"[+-]?\d+")
_COUNT_FLAG = re.compile(r"-\d+")
# How many files and folders a search may cover before the owner is asked instead.
MAX_SEARCHED = 50_000


@dataclass(frozen=True)
class _Reader:
    """What one program may be given.

    Attributes:
        letters: One-letter options without a value; they may be joined ("-la").
        long: Whole long options.
        numbers: Options followed by a number.
        texts: Options followed by any text that names no file to read.
        assigned: Long options written "--name=text", same rule.
        has_pattern: The first plain word is a pattern, unless one of `gives_pattern` is used.
        needs_path: Without a file it would wait for input.
        may_take_paths: Files and folders may be named.
    """

    letters: str = ""
    long: frozenset[str] = frozenset()
    numbers: frozenset[str] = frozenset()
    texts: frozenset[str] = frozenset()
    assigned: tuple[str, ...] = ()
    has_pattern: bool = False
    needs_path: bool = False
    may_take_paths: bool = True


_CONTEXT = frozenset({"-A", "-B", "-C", "-m"})
_READERS = {
    "pwd": _Reader(may_take_paths=False),
    "ls": _Reader("1AFRSadhlrt"),
    "cat": _Reader("bn", needs_path=True),
    "head": _Reader(numbers=frozenset({"-n", "-c"}), needs_path=True),
    "tail": _Reader(numbers=frozenset({"-n", "-c"}), needs_path=True),
    "wc": _Reader("clmw", needs_path=True),
    # -r skips links, where -R follows them.
    "grep": _Reader(
        "EFHLchilnorsvwx",
        numbers=_CONTEXT,
        texts=frozenset({"-e"}),
        assigned=("--include=", "--exclude=", "--exclude-dir="),
        has_pattern=True,
        needs_path=True,
    ),
    "rg": _Reader(
        "FHINSUcilnosvwx",
        long=frozenset({"--files", "--files-with-matches", "--ignore-case", "--line-number"}),
        numbers=_CONTEXT,
        texts=frozenset({"-e", "-g", "-t", "-T"}),
        assigned=("--glob=", "--type="),
        has_pattern=True,
    ),
}
_GIVES_PATTERN = frozenset({"-e", "--files"})


def is_reader(command: str, folder: Path) -> bool:
    """Whether a Bash command, run in `folder`, only reads files there that aren't secret.

    It may walk the whole folder, so call it off the event loop.

    Args:
        command: The command line.
        folder: The agent's folder, resolved. The command must run in it.
    """
    words = _words(command)
    if not words or words[0] not in _READERS or not _is_real_program(words[0], folder):
        return False
    reader = _READERS[words[0]]
    parsed = _parse(reader, words[1:])
    if parsed is None:
        return False
    try:
        return _may_read(words[0], reader, *parsed, folder)
    except OSError:  # A folder it can't enter, a name too long: the owner is asked.
        return False


def _may_read(
    program: str, reader: _Reader, flags: set[str], paths: list[str], folder: Path
) -> bool:
    """Whether what the options and paths name is all the agent's to read.

    Raises:
        OSError: A path can't be looked at.
    """
    if not all(_is_open(folder / path, folder) for path in paths):
        return False
    # Some greps search a named folder without -r too.
    has_folder = "-r" in flags or any((folder / path).is_dir() for path in paths)
    is_recursive = (
        program == "rg"
        or (program == "grep" and has_folder)
        or (program == "ls" and "-R" in flags)  # Names can be private too.
    )
    if (paths and not reader.may_take_paths) or (
        reader.needs_path and not paths and not is_recursive
    ):
        return False
    # The whole folder, whatever was named: which words are paths is the program's to say.
    return not (is_recursive and holds_secret(folder, MAX_SEARCHED))


def _words(command: str) -> list[str] | None:
    """The command's words, or None when it is more than one plain command."""
    words, position = [], 0
    while True:
        found = _TOKEN.match(command, position)
        if found is None:
            return None
        words.append(next(text for text in found.groups() if text is not None))
        position = found.end()
        if position == len(command):
            return words
        if command[position] != " ":
            return None
        while position < len(command) and command[position] == " ":
            position += 1


def _parse(reader: _Reader, words: list[str]) -> tuple[set[str], list[str]] | None:
    """The options (joined letters one by one) and the paths; None for an unknown option."""
    flags: set[str] = set()
    plain: list[str] = []
    rest = iter(words)
    for word in rest:
        if not word.startswith("-"):
            plain.append(word)
        elif word in reader.numbers or word in reader.texts:
            value = next(rest, None)
            if value is None or (word in reader.numbers and not _NUMBER.fullmatch(value)):
                return None
            flags.add(word)
        elif word in reader.long:
            flags.add(word)
        elif _COUNT_FLAG.fullmatch(word) and "-n" in reader.numbers:
            continue  # head -20
        elif len(word) > 1 and all(letter in reader.letters for letter in word[1:]):
            flags |= {f"-{letter}" for letter in word[1:]}
        elif not word.startswith(reader.assigned or ("\0",)):
            return None
    if reader.has_pattern and flags.isdisjoint(_GIVES_PATTERN):
        if not plain:
            return None
        plain = plain[1:]
    return flags, plain


def _is_open(path: Path, folder: Path) -> bool:
    """Whether a named path stays in the folder and is neither secret nor a private job's."""
    if path.name == "" or is_secret_path(path):
        return False
    # The folder of a private job is itself a private path, and its own to read.
    if is_private_path(path) and not is_private_path(folder):
        return False
    return path.resolve().is_relative_to(folder)


def _is_real_program(name: str, folder: Path) -> bool:
    """Whether the shell would find `name` outside the agent's folder. A PATH with an empty or
    relative entry depends on where the command runs, so it never passes."""
    entries = os.environ.get("PATH", "").split(os.pathsep)
    if not all(os.path.isabs(entry) for entry in entries):
        return False
    found = shutil.which(name)
    if found is None:
        return False
    return not any(p.is_relative_to(folder) for p in (Path(found), Path(found).resolve()))
