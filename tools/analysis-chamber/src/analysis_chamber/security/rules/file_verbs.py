"""Shell verbs and code calls that write or print files, shared by the path hooks.

personal_write_hook looks for WRITE_MARKERS and shell redirects into the repo,
raw_read_hook for PRINT_VERBS naming data/raw/signal, and env_file_hook for any of
them naming .env.
"""

import re

# An open() call's text before its mode: a nested call two deep
# (`open(os.path.join(os.path.expanduser('~'), 'x'), 'w')`). Each alternative starts
# with a different character, so matching stays linear. WRITE_MARKERS also keeps the
# plain `[^)]*` form, which reads a mode inside a call (`open(p, str('w'))`).
_CALL_ARGS = r"(?:[^()]|\((?:[^()]|\([^()]*\))*\))*"

# Shell verbs (PowerShell, cmd, POSIX) and code calls that write, move or delete files.
# `>` isn't here: it's a comparison in Python, so shell redirects are checked by target
# (SHELL_REDIRECT) instead.
WRITE_MARKERS = re.compile(
    # Shell verbs, but not as a file suffix, flag or method (`a.md`, `-rm`, `df.copy()`).
    r"(?<![\w.\\/-])(?:Set-Content|Add-Content|Out-File|New-Item|Copy-Item|Move-Item"
    r"|Remove-Item|Rename-Item|Tee-Object|Export-Csv|Expand-Archive|Compress-Archive|sc|ac"
    r"|ni|cpi|mi|ri|del|erase|copy|move|ren|mkdir|md|rmdir|rd|cp|mv|rm|touch|tee|sed\s+-i"
    # POSIX: a link (written through later), rsync, truncate, and dd, tar and unzip only
    # when they write (`of=`, extract, `-d`) within the next 300 characters: an
    # unbounded look ahead would rescan the rest from every `dd` of a long run.
    r"|ln|rsync|truncate|dd(?=[^;&|\n]{0,300}\bof=)|unzip(?=[^;&|\n]{0,300}\s-d\b)"
    r"|tar(?=[^;&|\n]{0,300}\s(?:(?-i:-\w*x)|--extract\b|x\w*f\b))"
    r"|robocopy|xcopy|git\s+(?:-C\s+(?:\S+\s+)?)?(?:add|commit|checkout|reset|restore|apply"
    r"|mv|rm|stash|clean|merge|rebase|pull))\b"
    # POSIX install only as the command (statement start, after sudo, or by its path),
    # so `pip install -r <repo>/req.txt` and `analysis-chamber install x` aren't writes.
    # Neither the spaces nor the path cross a start character, so a run of newlines or
    # `(` is read in linear time.
    r"|(?:^|(?<=[;&|\n({`]))[^\S\n]*(?:(?:sudo|doas)\s+(?:-\S+\s+)*)?"
    r"(?:[^\s;&|(){}`]*[\\/])?install\b(?!-)"
    # Code calls, incl. .NET's [IO.File]::WriteAllText; open() with a w, a or x mode.
    r"|\b(?:write_text|write_bytes|to_csv|to_parquet|to_excel|to_json|savefig|shutil"
    r"|os\.remove|os\.rename|os\.makedirs|unlink|json\.dump"
    r"|WriteAll(?:Text|Lines|Bytes)|AppendAll(?:Text|Lines))\b"
    rf"|\bopen\s*\((?:[^)]*|{_CALL_ARGS})['\"][wax][+bt]?['\"]",
    re.IGNORECASE,
)

# A shell redirect (`>`, `>>`, `2>`) and its target; not `->`, `=>` or `2>&1`. The
# target is one shell word, quoted parts and all (`"$HOME"/x`); a stray quote is kept.
SHELL_REDIRECT = re.compile(
    r"(?<![-=>])\d?>>?(?!&)\s*((?:\"[^\"]*\"|'[^']*'|[^\s;|&<>\"']|[\"'])+)"
)

# Shell verbs that print or search a file's text.
PRINT_VERBS = re.compile(
    r"\b(cat|type|Get-Content|gc|head|tail|more|less|Select-String|sls|findstr|grep|rg"
    r"|strings|Import-Csv|Format-Hex|od|xxd|awk|sed|jq|(?:python3?|py)\s+-m\s+json\.tool)\b",
    re.IGNORECASE,
)
