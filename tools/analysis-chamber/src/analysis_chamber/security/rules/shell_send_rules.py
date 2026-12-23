"""The shell-send hook's data: commands, imports, paths and hosts that can send.

The lead's shell can reach outbound channels without any MCP tool: gmcli (SMS), the
Signal tool CLIs (`mail send-self`, `rcs`, `sessions`, ...), the OAuth tokens behind
them, or a send API called straight from Python. Each rule is (label, pattern); a match
anywhere in a shell command or written script denies it. Python files get
PYTHON_SEND_RULES, where a CLI name only counts as a subprocess / os.system argument.
Names come from the [project.scripts] and src/ packages of tools/* and packages/*.
Update this file when a tool is added.
"""

import re

from analysis_chamber.security.common import STATEMENT_START

_CLI_NAMES = (
    "audiohub", "brief", "browser-tool", "browser-tool-visit", "calendar", "console",
    "contextmeter", "mail", "mail-digest", "assignment-check", "rcs", "sessions",
    "sleepmode", "usage", "vault", "whiteboard", "mcpshim", "gmcli", "gh",
)  # fmt: skip
_MODULE_NAMES = (
    "audiohub", "brief_tool", "browser_tool", "calendar_tool", "signal_console",
    "contextmeter", "mail_tool", "mail_digest", "rcs_tool", "claude_sessions", "sleepmode",
    "usage", "vault", "whiteboard", r"signal_\w+", "analysis_chamber", "googleauth",
    r"google\.oauth2", "google_auth_oauthlib", "googleapiclient", "twilio", "smtplib",
    "yagmail", "keyring", "secretstorage",
)  # fmt: skip

_CLI_ALTERNATION = "|".join(re.escape(name) for name in _CLI_NAMES)
_MODULE_ALTERNATION = "|".join(_MODULE_NAMES)
# Between a launcher's words: spaces, or `', '` in a Python argument list.
_WORD_BREAK = r"(?:\s+|[\"']\s*,\s*[\"'])"
# uv options that take a value, so `uv run --project tools/mail mail` finds `mail` as
# the command and `uv run python x.py --kind mail` doesn't.
_UV_VALUE_OPTIONS = (
    r"--(?:project|directory|with|with-editable|with-requirements|python|env-file|extra"
    rf"|group|only-group|no-group|package|index|from|config-file)(?:=\S+|{_WORD_BREAK}\S+)"
    r"|-[pw]\s+\S+"
)
# The words before a command: `uv run` / `uvx` and their options, in a shell command or
# a subprocess list (`['uv', 'run', 'rcs']`). `uv` alone isn't one (`print('uv sessions')`).
_UV_PREFIX = (
    rf"\b(?:uvx|uv{_WORD_BREAK}run)(?:{_WORD_BREAK}(?:{_UV_VALUE_OPTIONS}|-[\w-]+))*{_WORD_BREAK}"
)
# Python's launchers: subprocess (string or list), os.system / os.popen, the POSIX
# os.exec*, os.spawn*, os.posix_spawn*, pty.spawn and asyncio's subprocess calls, and a
# bare list-form call after `from subprocess import run` (`run(['mail', 'send-self'])`).
_PYTHON_LAUNCHERS = (
    r"\bsubprocess\.\w+\(\s*\[?\s*"
    r"|\b(?:os\.(?:system|popen|exec\w*|spawn\w*|posix_spawnp?)|pty\.spawn)\(\s*\[?\s*"
    r"|\bcreate_subprocess_(?:exec|shell)\(\s*"
    r"|\b(?:run|Popen|call|check_call|check_output)\(\s*\[\s*"
)
# A POSIX shell's name (sh, bash, zsh, dash, ksh, fish). Not after `-`, so `sh -sh -sh
# ...` has one start, not one per `sh` (each would scan the rest: quadratic).
_SHELL_NAME = r"(?<![\w-])(?:ba|z|da|k|fi)?sh"
# Launchers that run their argument as a command: Start-Process, cmd /c, powershell -c,
# Invoke-Expression, and on POSIX `sh -c` and its kin (`bash -lc`, `zsh -c`, `/bin/sh
# -ec`, `bash --norc -c`), `su [user] -c`, `script -qc`, a shell fed a here-string
# (`bash <<< '...'`), `eval`, and Python's.
_LAUNCHERS = (
    r"\bStart-Process\s+(?:-FilePath\s+)?|\bstart\s+|\bcmd(?:\.exe)?\s+/[ck]\s+"
    r"|\b(?:powershell|pwsh)(?:\.exe)?\s+(?:-\w+\s+)*?-c(?:ommand)?\s+"
    rf"|{_SHELL_NAME}\s+(?:-[\w-]+\s+)*?-\w*c\w*\s+|\beval\s+"
    # At most three words before su's or script's -c: an unbounded run of them would be
    # scanned again from every `su` (quadratic).
    r"|\b(?:su|script)\s+(?:[^\s;&|]+\s+){0,3}?(?:-\w*c\w*|--command)[=\s]\s*"
    rf"|{_SHELL_NAME}(?:\s+-[\w-]+)*\s*\d?<<<\s*"
    rf"|\b(?:Invoke-Expression|iex)\s+|{_PYTHON_LAUNCHERS}"
)
# Words that may come before a command in shell: `then`/`do`/`else`/`if`/`while`/`!`,
# wrappers that run their argument (`time`, `nohup`, `xargs`, `env`, and on POSIX
# `exec`, `command`, `sudo`, `setsid`, `nice`, `timeout 5`, ...) with their options
# (`env -i`, `nice -n 5`, `env -C /tmp`, `xargs -I{}`, `xargs -I %`, `timeout -s KILL
# 5`), also by path (`/usr/bin/env`), and `FOO=1` assignments.
_RUNNER_WORDS = (
    r"then|do|else|elif|if|while|until|xargs|env|nohup|time|exec|command|builtin|sudo"
    r"|doas|setsid|nice|ionice|stdbuf|chrt|taskset|watch"
)
_RUNNER_WORD = rf"(?:[\w.~/-]*/)?(?:{_RUNNER_WORDS})\b"
# An option's separate value. It can't start with `-` or be a prefix word, so
# `env -a -a ...` or `env -i env -i ...` has exactly one parse: an ambiguous value
# backtracks exponentially on a long run of options (ReDoS).
_OPTION_VALUE = rf"(?!{_RUNNER_WORD}|timeout\b)[\w.:/~${{}}%][\w.:/~${{}}%-]*"
_WRAPPER_OPTIONS = rf"(?:\s+-[^\s=;&|<>]+(?:=[^\s;&|<>]+|\s+{_OPTION_VALUE})?)*"
_SHELL_PREFIX_WORDS = (
    rf"(?:(?:!|{_RUNNER_WORD}){_WRAPPER_OPTIONS}\s+"
    rf"|timeout{_WRAPPER_OPTIONS}\s+[\d.]+[smhd]?\s+|\w+=\S*\s+)*"
)
# A command's name may be quoted and called with `&` (`& "mail" send-self`).
# Every start before it already ends in its spaces: a second `\s*` here would make a
# long run of spaces backtrack in polynomial time.
_QUOTED_NAME = r"(?:&\s*)?[\"']?"
# Start of a shell command: line start or after ; & | (with an optional `(` subshell),
# after `analysis-chamber gpu --`, after uv's options, or as a launcher's argument; then
# any prefix words and an optional quote. Inside `$(`, `{` or a backtick the name can't
# be quoted, so `"Done (mail $n)"`, `{ "usage $_" }` and `{ $_.mail }` aren't commands,
# and a `(` only counts at a statement start (`print('mail', 3)` isn't one). Each start
# takes its own trailing spaces, once; a break takes any whitespace but newlines (form
# feed and NBSP too), since each newline is a start of its own (a run of them would
# otherwise backtrack quadratically).
_SHELL_COMMAND_START = (
    rf"(?:(?:(?:^|[;&|\n])[^\S\n]*(?:\(\s*)?|\bgpu\s+--\s+|{_UV_PREFIX}|{_LAUNCHERS})"
    rf"{_SHELL_PREFIX_WORDS}{_QUOTED_NAME}"
    rf"|(?:\$\(|[{{`])\s*{_SHELL_PREFIX_WORDS})"
)
# In Python a line start, `--` or the word `start` is just code, a SQL comment or prose
# (`usage` alone in a method chain, `print('Start mail parsing')`), so only a uv prefix
# or a subprocess / os.system argument starts a command.
_PYTHON_COMMAND_START = rf"(?:{_UV_PREFIX}|{_PYTHON_LAUNCHERS}){_QUOTED_NAME}"

_CLI_LABEL = "a Signal tool CLI"


def _cli_rule(command_start: str) -> str:
    """The Signal-CLI pattern: a CLI name where a command starts, then an argument or end."""
    return (
        # An optional folder before the name: C:\x\, /usr/bin/, ~/.local/bin/, $HOME/bin/,
        # ${HOME:-x}/bin/. Braces only as a whole `${...}`: `{` starts a command, so a
        # bare one here would let each `{` of a long run rescan the rest (quadratic).
        rf"{command_start}(?:(?:[\w.~$\\/:-]|\$\{{[^\s{{}}$;&|]*\}})*[\\/])?"
        rf"(?:{_CLI_ALTERNATION})"
        # Followed by an argument or the end, so a Python line `sessions = ...` or
        # `usage.head()` isn't read as a command. A quote then a comma is a subprocess
        # argument list (['mail', 'send-self']).
        r"(?:\.exe)?(?:[\"']\s*,|[\"']?(?=[ \t]+[^\s=+\-*/%<>!:.,)\]]|[ \t]+-|\s*$|[;&|]))"
    )


# Imports at a statement start (line start, `;`, or the opening quote of
# `python -c "..."`): `import X`, `import os, X`, `from X[.y] import`; also `python -m X`
# and `importlib.import_module('X')` / `__import__('X')`. The English word "from" in
# a comment or string (`# rows from usage logs`) isn't an import.
_MODULE_RULE = (
    rf"{STATEMENT_START}(?:import\s+(?:[\w.]+\s*,\s*)*(?:{_MODULE_ALTERNATION})\b"
    rf"|from\s+(?:{_MODULE_ALTERNATION})(?:\.\w+)*\s+import\b)"
    rf"|(?<!\S)-m\s+(?:{_MODULE_ALTERNATION})\b"
    rf"|\b(?:import_module|__import__)\(\s*['\"](?:{_MODULE_ALTERNATION})\b"
)

# Rules that apply to shell and Python text alike.
_COMMON_RULES: tuple[tuple[str, str], ...] = (
    ("gmcli (SMS)", r"\bgmcli\b"),
    ("a Signal tool or Google auth module", _MODULE_RULE),
    (
        "a Signal tool or package project",
        r"--(?:project|directory|from|with-editable)[=\s]+[\"']?[^\s\"']*"
        r"(?:tools|packages)[\\/](?!analysis-chamber(?:[\"'\s]|$))",
    ),
    ("git push", r"\bgit\s+push\b"),
    (
        "a credential or state file",
        # Signal's token files: tools/*/.state (mail accounts, calendar token.bin,
        # rcs session), audiohub's .cache (Spotify token), the vault store, Claude
        # Code's login, and the usual home-folder credentials. On Linux also googleauth's
        # AES key (~/.local/share/signal/, $XDG_DATA_HOME/signal/ or
        # ${XDG_DATA_HOME:-~/.local/share}/signal/, or the Secret
        # Service via secret-tool), the keyring files, ~/.netrc and git's XDG
        # credential store.
        r"[\\/]\.state\b|^\.state\b|(?<![\w.-])token\.(?:json|bin|pickle)\b"
        r"|spotify-token\.json|audiohub[\\/]+\.cache\b|google_client\.json"
        r"|client_secrets?[\w.-]*\.json|credentials\.json|\.credentials\b|signal-vault"
        r"|daemon\.json|\.git-credentials|[\\/]\.ssh\b|[\\/]\.aws\b|[\\/]gh[\\/]hosts\.yml"
        r"|\.npmrc\b|\.netrc\b|[\\/]git[\\/]credentials\b"
        r"|(?:share|XDG_DATA_HOME)\}?[\\/]+signal(?![\w.-])"
        r"|[\\/]keyrings\b|\bsecret-tool\b|\bgnome-keyring|\bkwallet",
    ),
    (
        "a mail, SMS or messaging send API",
        # Send-MailMessage and System.Net.Mail on Windows; sendmail, mailx, mutt,
        # msmtp, ssmtp, swaks and smtp:// URLs on POSIX.
        r"\bsmtp\.[\w-]|Send-MailMessage|System\.Net\.Mail|gmail\.googleapis\.com"
        r"|\b(?:sendmail|mailx|mutt|neomutt|msmtp|ssmtp|swaks)\b|\bsmtps?://"
        r"|googleapis\.com/(?:upload/)?(?:gmail|calendar)|calendar-json\.googleapis"
        r"|oauth2\.googleapis\.com|messages\.google\.com|api\.twilio\.com"
        r"|graph\.microsoft\.com|outlook\.office|api\.sendgrid|api\.mailgun|hooks\.slack\.com"
        r"|slack\.com/api|discord(?:app)?\.com/api|api\.telegram\.org|api\.pushover\.net"
        r"|ntfy\.sh|api\.github\.com",
    ),
)


_CHAMBER_LABEL = "an analysis-chamber command other than gpu or install"
# A subcommand word after the name (not a `--flag`, not a path like
# tools\analysis-chamber --frozen), other than gpu and install. `', '` is a
# subprocess list (['analysis-chamber', 'start']).
_CHAMBER_SUBCOMMAND = (
    r"analysis-chamber(?:\.exe)?(?:[\"']\s*,\s*[\"']|[\"']?\s+)(?!(?:gpu|install)\b)[A-Za-z]"
)
# Shell: the name counts anywhere. Python has two rules so a string such as a
# User-Agent ("analysis-chamber research") isn't read as a command: one fires after
# a command start with any subcommand word, the second (below) fires anywhere but
# only on a real subcommand name.
_SHELL_CHAMBER_RULE = (_CHAMBER_LABEL, rf"\b{_CHAMBER_SUBCOMMAND}")
_PYTHON_CHAMBER_RULE = (
    _CHAMBER_LABEL,
    rf"{_PYTHON_COMMAND_START}(?:[\w.\\/:-]*[\\/])?{_CHAMBER_SUBCOMMAND}",
)
# Python also: the name anywhere, but only before a real subcommand, so a command
# held in a variable (cmd = 'analysis-chamber approve r1'; run(cmd, shell=True)) is
# caught while "analysis-chamber research (reads only)" still passes.
_PYTHON_CHAMBER_NAMED_RULE = (
    _CHAMBER_LABEL,
    r"\banalysis-chamber(?:\.exe)?(?:[\"']\s*,\s*[\"']|[\"']?\s+)"
    r"(?:serve|mcp|list|cancel|start|status|approve|ask|kit)\b",
)


def _compile(rules: tuple[tuple[str, str], ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Compile (label, pattern) rules, case-insensitive with ^ at every line start."""
    return tuple((label, re.compile(p, re.IGNORECASE | re.MULTILINE)) for label, p in rules)


# Shell: text fed into a shell runs a command these rules can't read, so it's denied:
# any pipe into one, also quoted, by path or behind prefix words (`| "bash"`,
# `| sudo -E bash`, `| /usr/bin/env bash`, `| xargs sh -c '{}'`, `| sh -c sh`), into
# PowerShell or cmd (`| iex`, `| Invoke-Expression`, `| pwsh -c -`, `| cmd`), a pipe
# into `source` or `.` (`| source /dev/stdin`), and process substitution (`bash <(...)`,
# `bash < <(...)`, `. <(...)`). Not `||`.
_PIPE_START = rf"(?<!\|)\|\s*{_SHELL_PREFIX_WORDS}{_QUOTED_NAME}"
_WINDOWS_SHELL = r"iex|Invoke-Expression|(?:powershell|pwsh|cmd)(?:\.exe)?"
_SHELL_PIPE_RULE = (
    "text piped into a shell",
    rf"{_PIPE_START}(?:(?:[\w.~:\\/-]*[\\/])?(?:{_SHELL_NAME}|{_WINDOWS_SHELL})(?![\w.-])"
    r"|(?:source|\.)(?=\s))"
    # `.` only as a command (after a space, a break or the start), not `diff a.<(...)`.
    rf"|(?:(?:{_SHELL_NAME}|(?<![\w-])source)(?:\s+-[\w-]+)*|(?<![^\s;&|(])\.)"
    r"\s+(?:<\s*)?<\(",
)
# An interpreter reading its script from a pipe (`| python`, `| perl -`, `| python -u`).
# `| python -m json.tool`, `| python x.py` and `| perl -ne '...'` read data, not code.
_INTERPRETER_PIPE_RULE = (
    "text piped into an interpreter",
    rf"{_PIPE_START}(?:[\w.~/-]*/)?(?:python[\d.]*|py|perl|ruby|node)(?:\.exe)?[\"']?"
    r"(?:\s+-\w+)*(?:\s+(?:-|/dev/stdin)(?=\s|$)|[ \t]*(?:$|[;&|)]))",
)

# For shell commands and shell scripts (.ps1, .sh, .bat, ...).
SHELL_SEND_RULES = _compile(
    (
        (_CLI_LABEL, _cli_rule(_SHELL_COMMAND_START)),
        _SHELL_CHAMBER_RULE,
        _SHELL_PIPE_RULE,
        _INTERPRETER_PIPE_RULE,
        *_COMMON_RULES,
    )
)
# For Python files (.py, .ipynb) being written or edited.
PYTHON_SEND_RULES = _compile(
    (
        (_CLI_LABEL, _cli_rule(_PYTHON_COMMAND_START)),
        _PYTHON_CHAMBER_RULE,
        _PYTHON_CHAMBER_NAMED_RULE,
        *_COMMON_RULES,
    )
)
