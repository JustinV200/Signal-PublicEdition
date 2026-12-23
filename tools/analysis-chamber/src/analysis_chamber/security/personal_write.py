"""PreToolUse hook that stops a personal run writing anywhere under the Signal repo.

Spec 13 / decision 48: a run whose manifest isn't explicitly non-personal (personal
True or still None) can't write under config.repo_root, so personal data never lands
in life/ or anywhere git could pick it up. File tools are checked exactly with
guard.is_under (resolves `..`, links and case; Git Bash /c/x paths too). Shell commands
and script files are best effort, one statement (line, `;`, `|`, `&&`) at a time: a
statement that names a repo path and writes is denied, except a copy whose destination
(a plain cp's one `-t` folder when it precedes every operand, else its last argument and
every `-t` folder; every copy after a bare `&` too, split both quote-aware and naively,
and the statement's own last argument) is outside the repo.
`--out <repo path>` style arguments are denied anywhere, and so is a shell redirect
(`> x`) whose target is in the repo. So reading life/ and writing into the run folder
stays allowed, and `>` in Python is a comparison.

TODO: best-effort gaps for shell and scripts: a repo path in a variable on one line and
the write on another, paths built at run time, env vars ($env:USERPROFILE...), `cd`
into the repo in one call and a relative write in the next, and writes through
programs whose names aren't in WRITE_MARKERS (`find -delete`, `perl -pi`, `git clone`,
`python -m venv`, `scp`, `patch`): add a verb there for each. A one-line read from the
repo and write into the run folder (`pd.read_csv(repo_path).to_csv('data/x.csv')`) is
one statement that names a repo path and writes, so it's still denied: split it over two
lines. Likewise extracting or copying out of the repo with `tar -C data`, `unzip -d
data` or `dd of=data/x` is denied (their destination isn't the last argument), and so
is `ls -o` / `ls -lo` on a repo path (read as an output option): those need per-command
destination parsing like cp's `-t`.
"""

import re
from typing import TYPE_CHECKING, Any

from analysis_chamber.guard import is_under
from analysis_chamber.security.common import (
    FILE_WRITE_TOOLS,
    MAX_PATH_CHARS,
    allow,
    code_text,
    collapse_escapes,
    deny,
    is_python_file,
    path_candidates,
    resolve_against,
    split_statements,
    strip_paths,
    written_path,
)
from analysis_chamber.security.rules.file_verbs import SHELL_REDIRECT, WRITE_MARKERS

if TYPE_CHECKING:  # type only: agents imports this package, so no runtime import back
    from analysis_chamber.agents.context import RunContext

# Copy commands whose last argument is the destination; a read-only source may be in
# the repo. robocopy, Move-Item and an rsync that removes its sources aren't here:
# robocopy's last word may be a file filter, and a move deletes the repo source.
_COPY_COMMAND = re.compile(
    r"^\s*(?:&\s*)?(cp|copy|Copy-Item|cpi|xcopy|rsync(?!.*--remove-source-files))\b",
    re.IGNORECASE,
)
# One whole shell word, quoted parts and all (`"$HOME"/x` is one word, not two).
_SHELL_WORD = r"(?:\"[^\"]*\"|'[^']*'|[^\s\"'])+"
_ARGUMENT = re.compile(_SHELL_WORD)
# Output-path options of scripts and cmdlets (`--out x`, `-OutFile x`, cp's
# `--target-directory=x`), and `-o` / wget's `-O`, which may come last in a bundle of
# short flags and have their value glued on (`-o x`, `-ox`, `curl -sSLo x`, `wget -qO
# x`). Those are case-sensitive: `-O` is curl's remote-name flag, but its value is a URL.
_OUTPUT_OPTION = re.compile(
    r"(?<!\S)(?:--?(?:o|out|output|outfile|out-file|outdir|out-dir|output-dir|output-file"
    r"|dest|destination|save|save-to|target|target-directory|to|write|directory-prefix)"
    rf"(?:=|\s+)|(?-i:-[A-Za-z]*[oO])(?:=|\s*))({_SHELL_WORD})",
    re.IGNORECASE,
)
# wget's folder option, `-P dir` (also bundled or glued: `-qP dir`, `-Pdir`). Only in
# a wget statement: `cp -P` and `grep -P` are flags.
_WGET = re.compile(r"\bwget\b", re.IGNORECASE)
_WGET_FOLDER = re.compile(rf"(?<!\S)-[A-Za-z]*P\s*({_SHELL_WORD})")
# cp's target folder flag, a whole argument word whose next word is the folder (`cp -t
# dir a b`, `cp -vt dir a`, `--target-directory dir`; `--target-directory=dir` glues
# it). The bundle holds only cp's own flag letters, so PowerShell's `cp -Container`
# isn't read as one, and a `-t` inside a quoted word (`"x -t data"`) isn't either.
_CP_TARGET_FLAG = re.compile(r"-[abdfHiklLnPpRrsSuvxZ]*t")
# Its long form, which getopt_long and clap also take abbreviated (`--t dir`, `--ta=dir`).
_CP_TARGET_LONG = "--target-directory"
# The `-t` folder is trusted alone only in a plain cp statement; anything else is judged
# by both the `-t` folder and the last argument. Not plain: syntax that runs a command or
# changes what a word means (`$(`, backticks, `<(`, subshells, braces, variables, globs,
# escapes, quotes, a PowerShell `@` splat, a `~` or `~+`), any whitespace but space,
# tab and newline (bash doesn't split on `\v` or NBSP, so `\v-t` is a source file; and
# PowerShell breaks on `\r`), any redirect or fd duplication (`cp <<< -t /tmp/a ...`
# swallows the next word, `cp >& -t ...` closes fd 1), `&` or a `#` comment...
_CP_NOT_PLAIN = re.compile(r"[`$(){}*?\[\\<>&#'\"@~]|[^\S \t\n]")
# ...or a word after which `-t` may not be the flag: `--` (file names follow), `-S` in
# any short bundle, and `--suffix`, `--sparse`, `--no-preserve` (abbreviated too, and a
# `--target-directory` abbreviation), which take the next word as their value.
_CP_SHIFTING_WORD = re.compile(
    r"--|-[A-Za-z]*S\S*|--(?:su|sp|n)\S*|--t(?!arget-directory(?:=|$))\S*"
)
# Not a copy's argument: fd duplications (`2>&1`, `>&2`) and a lone `&` (run in the
# background, or another command after it).
_FD_DUPLICATION = re.compile(r"\d*[<>]&\d*-?")
# A quoted word or escaped character (kept whole), or a lone `&` outside them (split on).
# Each alternative fails at most once per quote kind, so a scan stays linear.
_BACKGROUND_SCAN = re.compile(r"\"[^\"]*\"|'[^']*'|\\.|(?<![&|])&(?![&>])", re.DOTALL)
# A lone `&` anywhere, quotes ignored: the fail-closed second split, since the scan above
# isn't bash-accurate on escaped quotes (`"a\"b"`, `$'a\'b'`, `"$(printf '\"')"`).
_LONE_AMPERSAND = re.compile(r"(?<![&|])&(?![&>])")


def _in_repo(raw_path: str, ctx: "RunContext") -> bool:
    """Whether a raw path (quotes allowed, relative to the run folder) is under the repo.

    Every quote is dropped, so a shell word quoted in parts (`"$HOME"/x`) reads whole.
    A path longer than MAX_PATH_CHARS counts as in the repo (too slow to resolve).
    """
    path = raw_path.replace("'", "").replace('"', "")
    if len(path) > MAX_PATH_CHARS:
        return True
    return bool(path) and is_under(resolve_against(path, ctx.run_dir), ctx.config.repo_root)


def _cp_targets(words: list[str]) -> list[str]:
    """Every cp `-t` / `--target-directory` folder among its argument words, in order.

    One entry per flag word ("" when its value is missing), since uutils and BusyBox
    take several and use the last. Quotes are dropped first, so a quoted flag (`'-t'
    repo/`) is still found.
    """
    words = [word.replace("'", "").replace('"', "") for word in words]
    targets = []
    for word, following in zip(words, [*words[1:], ""], strict=True):
        name, glued, value = word.partition("=")
        if len(name) > 2 and _CP_TARGET_LONG.startswith(name):
            targets.append(value if glued else following)
        elif _CP_TARGET_FLAG.fullmatch(word):
            targets.append(following)
    return targets


def _copy_destinations(copy: str, command: str, statement: str) -> list[str]:
    """Where one copy command may write: its last non-flag argument and cp's `-t` folders.

    A plain cp statement (see _CP_NOT_PLAIN, _CP_SHIFTING_WORD) with one `-t`, before
    every operand, writes only to that folder. Otherwise all are returned, so a
    misread `-t` can't hide the real destination: fail closed. A `-t` after an operand
    is a source file under POSIXLY_CORRECT (getopt stops at the first operand). copy is
    the cleaned copy text; statement is the raw text it came from, before redirects and
    fd duplications are cut, since that cleanup can misread them (`cp >& -t /tmp/a
    repo/`: bash reads `>&-` and the word `t`).
    """
    words = _ARGUMENT.findall(copy)[1:]
    arguments = [word for word in words if not word.startswith("-")]
    last = arguments[-1] if arguments else ""
    targets = _cp_targets(words) if command.lower() == "cp" else []
    if not targets:
        return [last]
    # The leading flags plus the first operand: `-t` found here precedes every operand.
    first_operand = words.index(arguments[0]) if arguments else len(words)
    leading = bool(_cp_targets(words[: first_operand + 1]))
    plain = len(targets) == 1 and targets[0] and leading and not _CP_NOT_PLAIN.search(statement)
    if plain and not any(_CP_SHIFTING_WORD.fullmatch(word) for word in words):
        return targets
    return list(dict.fromkeys([*targets, last]))  # each path once: resolving one is slow


def _split_background(text: str) -> list[str]:
    """Text cut at each bare `&`; one inside quotes or escaped (`"a&b"`, `a\\&b`) stays."""
    parts, start = [], 0
    for match in _BACKGROUND_SCAN.finditer(text):
        if match.group(0) == "&":
            parts.append(text[start : match.start()])
            start = match.end()
    return [*parts, text[start:]]


def _names_repo_and_writes(text: str, ctx: "RunContext") -> bool:
    """Whether text names a repo path and holds a write verb or call."""
    if not any(_in_repo(raw, ctx) for raw in path_candidates(text)):
        return False
    return bool(WRITE_MARKERS.search(strip_paths(text)))


def _parts_write_repo(parts: list[str], statement: str, ctx: "RunContext") -> bool:
    """Whether any copy among `&`-separated parts, or the non-copies together, write the repo.

    statement is the raw statement the parts were cut from (see _copy_destinations).
    """
    others = []
    for part in parts:
        copy = _COPY_COMMAND.match(part)
        if copy is None:
            others.append(part)
        elif any(_in_repo(d, ctx) for d in _copy_destinations(part, copy.group(1), statement)):
            return True
    return _names_repo_and_writes(" & ".join(others), ctx)


def _copies_write_repo(statement: str, ctx: "RunContext") -> bool:
    """Whether a statement that starts with a copy writes into the repo.

    The whole statement's destination is checked first, as if it were one copy (so a
    misread `&` can't hide it). A bare `&` runs another command (`cp a b & cp c d`), so
    the statement is also split on it twice, quote-aware and naively (quotes ignored),
    and each split's parts are judged: each copy by its destination, the commands that
    aren't copies together as a statement. Any denial wins, so an extra split can only
    make the guard stricter. Redirects and fd duplications aren't arguments (redirects
    are checked apart).
    """
    text = SHELL_REDIRECT.sub(" ", _FD_DUPLICATION.sub(" ", statement))
    whole = _COPY_COMMAND.match(text)
    if whole and any(_in_repo(d, ctx) for d in _copy_destinations(text, whole.group(1), statement)):
        return True
    splits = (_split_background(text), _LONE_AMPERSAND.split(text))
    return any(_parts_write_repo(parts, statement, ctx) for parts in splits)


def _statement_writes_repo(statement: str, ctx: "RunContext") -> bool:
    """Whether one statement names a repo path and writes, other than copying out of it."""
    if not _names_repo_and_writes(statement, ctx):
        return False
    return _copies_write_repo(statement, ctx) if _COPY_COMMAND.match(statement) else True


def _output_paths(text: str) -> list[str]:
    """Distinct output-option values in shell or script text (`--out x`, wget's `-P x`)."""
    paths = [match.group(1) for match in _OUTPUT_OPTION.finditer(text)]
    for statement in split_statements(text):
        if _WGET.search(statement):
            paths += [match.group(1) for match in _WGET_FOLDER.finditer(statement)]
    return list(dict.fromkeys(paths))


def _redirects_into_repo(text: str, ctx: "RunContext") -> bool:
    """Whether a shell redirect (`> x`, `>> x`, `2> x`) targets a repo path."""
    # Each distinct target once: resolving one costs a disk lookup per path part.
    targets = dict.fromkeys(match.group(1) for match in SHELL_REDIRECT.finditer(text))
    return any(_in_repo(target, ctx) for target in targets)


def is_repo_write(tool_name: str, tool_input: dict[str, Any], ctx: "RunContext") -> bool:
    """Whether a tool call would write under ctx.config.repo_root.

    Args:
        tool_name: The SDK tool name.
        tool_input: The tool's input dict.
        ctx: The run (run_dir for relative paths, config.repo_root).

    Returns:
        True for a file write into the repo, an output option naming a repo path, or a
        shell or script statement that names a repo path and writes into it.

    Raises:
        OSError: An edited script exists but can't be read.
    """
    target = written_path(tool_input) if tool_name in FILE_WRITE_TOOLS else None
    if target and _in_repo(target, ctx):
        return True
    code = code_text(tool_name, tool_input, ctx.run_dir)
    if not code:
        return False
    text = collapse_escapes(code)
    if any(_in_repo(path, ctx) for path in _output_paths(text)):
        return True
    # `>` is a comparison in Python, so only shell text has its redirects checked.
    if not is_python_file(tool_name, tool_input) and _redirects_into_repo(text, ctx):
        return True
    return any(_statement_writes_repo(part, ctx) for part in split_statements(text))


async def personal_write_hook(
    hook_input: dict[str, Any], tool_use_id: str | None, context: Any, *, ctx: "RunContext"
) -> dict[str, Any]:
    """PreToolUse hook (SDK HookCallback signature, `ctx` bound by build_hooks).

    build_hooks only adds it when ctx.manifest.personal is not False; it checks the
    flag again so a stale binding can't let a personal run through.

    Returns:
        A deny output for writes under the repo, else an empty output.
    """
    if ctx.manifest.personal is False:
        return allow()
    tool_name = str(hook_input.get("tool_name", ""))
    if is_repo_write(tool_name, hook_input.get("tool_input") or {}, ctx):
        return deny(
            "This is a personal run: nothing may be written under "
            f"{ctx.config.repo_root}. Keep every file in the run folder {ctx.run_dir}."
        )
    return allow()
