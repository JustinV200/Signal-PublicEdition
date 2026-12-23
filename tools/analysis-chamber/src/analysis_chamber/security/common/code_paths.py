"""Find file paths inside shell commands and script text, for the path-based hooks.

personal_write_hook and shell_send_hook both need the paths a command names, written
the ways an agent writes them: C:\\x, C:/x, Python's "C:\\\\x", relative ..\\ or ../
climbs (resolved against the run folder by the caller), and home paths (~/x, ~user/x,
$HOME/x, ${HOME}/x, "$HOME"/x). On Windows a /c/x path is Git Bash's C:\\x; on POSIX any
/x path is absolute.
"""

import os
import re
from pathlib import Path

_IS_WINDOWS = os.name == "nt"
# Linux's PATH_MAX: no real path is longer. Resolving one costs a disk lookup per part
# (and on Windows a case fold of the whole path per part), so the hooks treat a longer
# path as a hit rather than spend seconds resolving it.
MAX_PATH_CHARS = 4096
# Characters that end a path inside a command or script.
_PATH_TAIL = r"[^\s'\"|;&<>`,()]*"
# Absolute Windows paths (C:\..., C:/...).
_WINDOWS_PATH = re.compile(rf"[A-Za-z]:[\\/]{_PATH_TAIL}")
# A path glued to a one-letter option (`-o/x`, `-C$HOME/x`) starts right after the letter.
_GLUED_TO_OPTION = r"(?<=\s-[A-Za-z])"
# Git Bash paths (/c/...), not the // of a URL or the tail of a relative path.
_GIT_BASH_PATH = re.compile(rf"(?:(?<![\w./:])|{_GLUED_TO_OPTION})/[A-Za-z]/{_PATH_TAIL}")
# POSIX absolute paths (/home/..., //home/...): not a URL's // (the `:` before it), the
# tail of a relative or home path (`a/b`, `~/b`, `${HOME}/b`), or a lone `/` (division;
# `cmd /c` is Windows-only).
_POSIX_PATH = re.compile(
    rf"(?:(?<![\w./:~}}\\])|{_GLUED_TO_OPTION})/+[^\s'\"|;&<>`,()/]{_PATH_TAIL}"
)
# The prefix of a home path: ~ or ~user, $HOME, ${HOME} or any expansion of it
# (${HOME:-x}, ${HOME%/}, ${HOME#x}; not ${HOMEDIR}), then a separator, the end or a
# path terminator. An expansion is read up to 256 characters: an unbounded one would
# rescan the rest from every `${HOME%` of a long run (quadratic).
_HOME_PREFIX = (
    r"(?:~([\w.-]*)|\$HOME\b|\$\{HOME(?:[^\w}][^}]{0,256})?\})(?=[\\/]|$|[\s'\"|;&<>`,()])"
)
_HOME_PATH = re.compile(rf"(?:(?<![\w./\\$])|{_GLUED_TO_OPTION}){_HOME_PREFIX}{_PATH_TAIL}")
_HOME_WHOLE = re.compile(rf"^{_HOME_PREFIX}")
# A quote touching a separator (`"$HOME"/x`, `~/'work'/x`): dropped before paths are
# read, so a path quoted in parts reads whole.
_QUOTE_AT_SEPARATOR = re.compile(r"[\"'](?=[\\/])|(?<=[\\/])[\"']")
# A whole path that is a Git Bash drive path (/c or /c/...), as a file tool may get it.
_GIT_BASH_WHOLE = re.compile(r"^/([A-Za-z])(?=/|$)")
# POSIX reads //x and ///x as /x (pathlib keeps a leading // apart).
_LEADING_SLASHES = re.compile(r"^/{2,}")
# Relative paths that climb out of the working folder.
_CLIMBING_PATH = re.compile(rf"(?<![\w:/\\.])\.\.[\\/]{_PATH_TAIL}")
# A rooted path is Git Bash's /c/x on Windows and an absolute path on POSIX.
_ROOTED_PATH = _GIT_BASH_PATH if _IS_WINDOWS else _POSIX_PATH
_PATH_PATTERNS = (_WINDOWS_PATH, _ROOTED_PATH, _HOME_PATH, _CLIMBING_PATH)
# Suffixes of a program run by its path (`C:\x\robocopy.exe`); other names with a `.`
# are data files, whose name may happen to be a verb (`touch.md`).
_PROGRAM_SUFFIXES = frozenset({"exe", "com", "bat", "cmd"})


def collapse_escapes(code: str) -> str:
    """Turn Python-escaped doubled backslashes into single ones."""
    return code.replace("\\\\", "\\")


def drop_split_quotes(text: str) -> str:
    """Text without the quotes that touch a separator: `"$HOME"/x` reads as `$HOME/x`.

    So a shell word quoted in parts (`~/'.ssh'/id_rsa`) reads whole.
    """
    return _QUOTE_AT_SEPARATOR.sub("", text)


def path_candidates(text: str) -> list[str]:
    """Every distinct path-like string in text, raw, in order; resolve_against reads each.

    Distinct, since callers resolve each one on disk: a long run of one path would
    otherwise cost a resolve per copy.
    """
    text = drop_split_quotes(text)
    matches = (match.group(0) for pattern in _PATH_PATTERNS for match in pattern.finditer(text))
    return list(dict.fromkeys(matches))


def strip_paths(text: str) -> str:
    """Text with each path cut to a suffix-less last part, so words in paths aren't verbs.

    `/usr/bin/rm a` keeps the `rm` it runs, while `cat /x/rm/touch.md` keeps nothing: a
    file name with a data suffix isn't a command. Quotes touching a separator go.
    """
    text = drop_split_quotes(text)
    for pattern in _PATH_PATTERNS:
        text = pattern.sub(lambda match: f" {_last_part(match.group(0))} ", text)
    return text


def _last_part(path: str) -> str:
    """A path's last part when it may be a program (`rm`, `robocopy.exe`), else "".

    "" for a path ending in a separator or a data file name (`touch.md`, `copy.csv`).
    """
    last_part = path.replace("\\", "/").rsplit("/", 1)[-1]
    _, dot, suffix = last_part.rpartition(".")
    is_program = not dot or suffix.lower() in _PROGRAM_SUFFIXES
    return last_part if is_program else ""


def _home_text(match: re.Match[str]) -> str:
    """The folder a _HOME_PREFIX match names (~user is home's sibling), slashes forward."""
    home = Path.home()
    user = match.group(1)
    if user and user != home.name:
        home = home.parent / user
    return str(home).replace("\\", "/")


def resolve_against(raw_path: str, base_dir: Path) -> Path:
    """An absolute path for a raw path; relative ones are taken from base_dir.

    ~, $HOME and ${HOME} become the user's home, and ~user its sibling folder (the
    usual /home/user layout). On Windows a Git Bash drive path (/c/x) is read as c:/x;
    on POSIX it's the real folder /c/x, and a leading // is /.
    """
    path_text = _HOME_WHOLE.sub(_home_text, raw_path)
    if _IS_WINDOWS:
        path_text = _GIT_BASH_WHOLE.sub(r"\1:", path_text)
    else:
        path_text = _LEADING_SLASHES.sub("/", path_text)
    path = Path(path_text)
    return path if path.is_absolute() else base_dir / path
