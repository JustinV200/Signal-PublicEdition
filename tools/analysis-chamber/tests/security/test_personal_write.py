"""Security table for personal_write_hook: personal runs never write under the repo."""
# ruff: noqa: E501 -- security tables keep one case per line so they read as tables

import os
import time

import pytest
from support.security_hooks import for_this_os, hook_input, is_deny

from analysis_chamber.security import personal_write_hook

# (tool name, tool input, blocked for a personal run?). Relative paths are run-folder
# relative; the run folder is under tmp_path, outside the repo. Rows naming C:\ or /c/
# run on Windows only, rows naming /home/ on POSIX only (conftest's REPO_ROOT).
ON_POSIX = os.name != "nt"
WRITE_TABLE = [
    ("Write", {"file_path": r"C:\work\Signal\life\a.md", "content": "x"}, True),
    ("Write", {"file_path": r"c:\work\SIGNAL\life\a.md", "content": "x"}, True),
    ("Write", {"file_path": "C:/Work/Signal/life/a.md", "content": "x"}, True),
    ("Write", {"file_path": r"C:\work\Other\..\Signal\life\a.md", "content": "x"}, True),
    ("Edit", {"file_path": r"C:\work\Signal\tools\x.py", "old_string": "a", "new_string": "b"}, True),
    ("NotebookEdit", {"notebook_path": r"C:\work\Signal\n.ipynb", "new_source": "1"}, True),
    ("Write", {"file_path": "report.md", "content": "x"}, False),
    ("Write", {"file_path": r"C:\work\Signal-private\a.md", "content": "x"}, False),
    ("Bash", {"command": r"echo x > C:\work\Signal\life\a.md"}, True),
    ("Bash", {"command": "cp out.csv /c/work/Signal/life/"}, True),
    ("PowerShell", {"command": r"Set-Content -Path C:\work\Signal\life\a.md -Value x"}, True),
    ("PowerShell", {"command": r"'x' | Out-File 'C:\work\Signal\life\a.md'"}, True),
    ("PowerShell", {"command": r"Get-Content C:\work\Signal\life\a.md"}, False),  # read only
    ("PowerShell", {"command": r"Get-Content C:\work\Signal\x.md 2>$null"}, False),
    ("PowerShell", {"command": "Set-Content report.md x"}, False),
    ("Write", {"file_path": "code/w.py", "content": "open(r'C:\\Work\\Signal\\life\\a.md', 'w')"}, True),
    ("Write", {"file_path": "code/w.py", "content": "df.to_csv('C:\\\\Work\\\\Signal\\\\life\\\\t.csv')"}, True),
    ("Write", {"file_path": "code/w.py", "content": "df.to_csv('data/clean/t.csv')"}, False),
    ("Write", {"file_path": "/c/work/Signal/life/a.md", "content": "x"}, True),  # Git Bash path
    ("Bash", {"command": r"git -C C:\work\Signal add life/a.md"}, True),
    ("PowerShell", {"command": r"python code/a.py --in C:\work\Signal\life\x.csv --out C:\work\Signal\life\y.csv"}, True),
    ("PowerShell", {"command": r"iwr https://example.org/x.csv -OutFile C:\work\Signal\life\x.csv"}, True),
    # Reading from the repo and writing into the run folder is fine.
    ("PowerShell", {"command": r"Get-Content C:\work\Signal\life\a.md | Set-Content notes.md"}, False),
    ("PowerShell", {"command": r"Copy-Item C:\work\Signal\life\x.csv data\raw\ "}, False),
    ("PowerShell", {"command": r"python code/a.py C:\work\Signal\life\x.csv --out data/y.csv"}, False),
    ("PowerShell", {"command": r"python code/a.py C:\work\Signal\life\a.md report.md"}, False),
    ("Write", {"file_path": "code/w.py", "content": "df = pd.read_csv(r'C:\\Work\\Signal\\life\\x.csv')\ndf.to_csv('data/clean/x.csv')"}, False),
    # `>` is a comparison in Python; in shell only a redirect into the repo counts.
    ("PowerShell", {"command": r"python code/a.py C:\work\Signal\life\x.csv > logs/a.txt"}, False),
    ("Bash", {"command": r"python code/a.py > C:\work\Signal\life\out.txt"}, True),
    ("Write", {"file_path": "code/w.py", "content": "df = pd.read_csv(r'C:\\Work\\Signal\\life\\x.csv')[lambda d: d.n > 0]  # -> data/clean"}, False),
    ("Write", {"file_path": "code/w.py", "content": "pd.read_csv(r'C:\\Work\\Signal\\life\\x.csv').to_csv('data/clean/x.csv')"}, True),  # one line: still denied
    ("PowerShell", {"command": r"[IO.File]::WriteAllText('C:\work\Signal\life\a.md', 'x')"}, True),
    # An edit is checked against the whole script after it (files in conftest).
    ("Edit", {"file_path": "code/old_write.py", "old_string": "data/clean/t.csv", "new_string": r"C:\work\Signal\life\t.csv"}, True),
    # POSIX: the repo is /home/sam/work/Signal, and case matters.
    ("Write", {"file_path": "/home/sam/work/Signal/life/a.md", "content": "x"}, True),
    ("Write", {"file_path": "/home/sam/work/Other/../Signal/life/a.md", "content": "x"}, True),
    ("Write", {"file_path": "/home/sam/work/SIGNAL/life/a.md", "content": "x"}, False),  # another folder on Linux
    ("Write", {"file_path": "/home/sam/work/Signal-private/a.md", "content": "x"}, False),
    ("Bash", {"command": "echo x > /home/sam/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "cp out.csv /home/sam/work/Signal/life/"}, True),
    ("Bash", {"command": "/usr/bin/cp out.csv /home/sam/work/Signal/life/"}, True),  # a verb run by its path
    ("Bash", {"command": "mv /home/sam/work/Signal/life/a.md /tmp/"}, True),
    ("Bash", {"command": "sed -i 's/a/b/' /home/sam/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "python code/a.py | tee -a /home/sam/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "git -C /home/sam/work/Signal add life/a.md"}, True),
    ("Bash", {"command": "curl -o /home/sam/work/Signal/life/x.csv https://example.org/x.csv"}, True),
    ("Write", {"file_path": "code/w.sh", "content": "#!/bin/bash\ntouch /home/sam/work/Signal/life/a.md"}, True),
    ("Write", {"file_path": "code/w.py", "content": "open('/home/sam/work/Signal/life/a.md', 'w')"}, True),
    ("Bash", {"command": "cat /home/sam/work/Signal/life/a.md"}, False),
    ("Bash", {"command": "cat /home/sam/work/Signal/life/a.md | tee notes.md"}, False),
    ("Bash", {"command": "cp /home/sam/work/Signal/life/x.csv data/raw/"}, False),
    ("Bash", {"command": "python code/a.py /home/sam/work/Signal/life/x.csv > logs/a.txt 2>/dev/null"}, False),
    ("Write", {"file_path": "code/w.py", "content": "df = pd.read_csv('/home/sam/work/Signal/life/x.csv')\ndf.to_csv('/tmp/x.csv')"}, False),
    # Home paths (~, $HOME, ${HOME}), on both OSes; conftest's HOME holds work/Signal.
    ("Bash", {"command": "touch ~/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "echo x >> $HOME/work/Signal/life/a.md"}, True),
    ("Bash", {"command": 'echo x > "${HOME}/work/Signal/life/a.md"'}, True),
    ("Write", {"file_path": "~/work/Signal/life/a.md", "content": "x"}, True),
    ("Write", {"file_path": "code/w.py", "content": "Path('~/work/Signal/life/a.md').expanduser().write_text('x')"}, True),
    # open() with a nested call before its mode, one or two deep; a read stays allowed.
    ("Write", {"file_path": "code/w.py", "content": "open(os.path.expanduser('~/work/Signal/life/a.md'), 'w')"}, True),
    ("Write", {"file_path": "code/w.py", "content": "with open(str(Path('~/work/Signal/life/a.md').expanduser()), mode='a') as f:"}, True),
    ("Write", {"file_path": "code/w.py", "content": "text = open(os.path.expanduser('~/work/Signal/life/a.md')).read()"}, False),
    ("Bash", {"command": "cat ~/work/Signal/life/a.md > notes.md"}, False),
    ("Write", {"file_path": "code/w.py", "content": "df[~mask].to_csv('data/clean/x.csv')"}, False),
    # A mode inside a call, and home paths quoted in parts or in other forms.
    ("Write", {"file_path": "code/w.py", "content": "open('~/work/Signal/life/a.md', str('w'))"}, True),
    ("Bash", {"command": "echo x > //home/sam/work/Signal/life/a.md"}, True),
    ("Bash", {"command": 'echo x > "$HOME"/work/Signal/life/a.md'}, True),
    ("Bash", {"command": "touch ~/'work'/Signal/life/a.md"}, True),
    ("Bash", {"command": 'touch "${HOME}"/work/Signal/life/a.md'}, True),
    ("Bash", {"command": "touch ${HOME:?}/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "touch ${HOME%/}/work/Signal/life/a.md"}, True),
    ("Bash", {"command": 'cp out.csv "$HOME"/work/Signal/life/'}, True),  # a copy's destination quoted in parts
    ("Bash", {"command": "touch ~sam/work/Signal/life/a.md"}, ON_POSIX),  # ~user is home's sibling: /home/sam
    # POSIX write verbs, and wget's -P folder.
    ("Bash", {"command": "ln -s ~/work/Signal/life/a.md data/a.md"}, True),  # written through later
    ("Bash", {"command": "rsync -a out/ ~/work/Signal/life/"}, True),
    ("Bash", {"command": "install -m 644 out.csv ~/work/Signal/life/"}, True),
    ("Bash", {"command": "dd if=out.bin of=$HOME/work/Signal/life/a.bin"}, True),
    ("Bash", {"command": "truncate -s 0 ~/work/Signal/life/a.md"}, True),
    ("Bash", {"command": "tar -xzf out.tgz -C ~/work/Signal/life"}, True),
    ("Bash", {"command": "unzip out.zip -d ~/work/Signal/life"}, True),
    ("Bash", {"command": "wget -P ~/work/Signal/life https://example.org/x.csv"}, True),
    ("Bash", {"command": "cp -t ~/work/Signal/life out.csv"}, True),  # cp's target folder first
    ("Bash", {"command": "cp -vt ~/work/Signal/life out.csv"}, True),
    ("Bash", {"command": "cp --target-directory=~/work/Signal/life out.csv"}, True),
    ("Bash", {"command": "wget -P$HOME/work/Signal/life https://example.org/x.csv"}, True),
    ("Bash", {"command": "curl -sSLo ~/work/Signal/life/x https://example.org/x.csv"}, True),  # bundled flags
    ("Bash", {"command": "wget -qO ~/work/Signal/life/x https://example.org/x.csv"}, True),
    ("Bash", {"command": "curl -sSLo /home/sam/work/Signal/life/x https://example.org/x.csv"}, True),
    ("Bash", {"command": "curl -o/home/sam/work/Signal/life/x https://example.org/x.csv"}, ON_POSIX),  # glued
    ("Bash", {"command": "touch ${HOME#x}/work/Signal/life/a.md"}, True),
    # A copy's destination past a redirect or `&`.
    ("Bash", {"command": "cp out.csv ~/work/Signal/life/ 2>&1"}, True),
    ("Bash", {"command": "cp -r out/ ~/work/Signal/life/ 2>&1 | tail -3"}, True),
    ("Bash", {"command": "cp out.csv ~/work/Signal/life/ &"}, True),
    # Copying out of the repo, and flags that only look like output options.
    ("Bash", {"command": "cp -t data C:/work/Signal/life/x.csv"}, False),
    ("Bash", {"command": "cp --target-directory=data C:/work/Signal/life/x.csv"}, False),
    ("Bash", {"command": "cp -P ~/work/Signal/life/a.csv data/ 2>&1"}, False),
    ("Bash", {"command": "rsync -a ~/work/Signal/life/x/ data/x/"}, False),
    ("Bash", {"command": "ls -t ~/work/Signal/life | head"}, False),
    ("Bash", {"command": "ls -t C:/work/Signal/life"}, False),
    # A path glued to a one-letter option.
    ("Bash", {"command": "tar -xzf out.tgz -C$HOME/work/Signal/life"}, True),
    ("Bash", {"command": "curl -o$HOME/work/Signal/life/x.csv https://example.org/x.csv"}, True),
    ("Bash", {"command": "tar -czf data/life.tgz ~/work/Signal/life"}, False),  # reads only
    ("Bash", {"command": "uv pip install -r ~/work/Signal/life/req.txt"}, False),  # install not as the command
    # A data file named like a verb is read, not run; a program by its path still runs.
    ("PowerShell", {"command": r"Get-Content C:\work\Signal\life\touch.md"}, False),
    ("Bash", {"command": "cat /home/sam/work/Signal/life/copy.md"}, False),
    ("PowerShell", {"command": r"& C:\Windows\System32\robocopy.exe out C:\work\Signal\life"}, True),
    # Every copy after a lone `&`, and `-t` only as a whole word (regressions).
    ("Bash", {"command": "cp data/x.csv /tmp & cp data/x.csv ~/work/Signal/life/x.csv"}, True),
    ("Bash", {"command": "cp -t data data/y & cp data/x.csv ~/work/Signal/life/x.csv"}, True),
    ("Bash", {"command": "rsync data/x.csv data/ & rsync data/x.csv ~/work/Signal/life/"}, True),
    ("Bash", {"command": "cp data/x.csv /tmp & touch ~/work/Signal/life/x.csv"}, True),
    # A quoted or escaped `&` doesn't split the copy (regressions).
    ("Bash", {"command": 'cp "a&b" C:/work/Signal/life/x.csv'}, True),
    ("Bash", {"command": r"cp a\&b C:/work/Signal/life/x.csv"}, True),
    ("Bash", {"command": 'cp "data/&x" "C:/work/Signal/life/x"'}, True),
    # An escaped quote can't hide a real `&` from the split (regressions).
    ("Bash", {"command": r'cp -t /tmp "a\"b" & cp a "C:/work/Signal/life/x"'}, True),
    ("Bash", {"command": 'cp -t /tmp "$(printf \'\\"\')" & cp a "C:/work/Signal/life/x"'}, True),
    ("PowerShell", {"command": r'Copy-Item "a&b" C:\work\Signal\life\x.csv'}, True),
    ("PowerShell", {"command": r'copy "x & y" C:\work\Signal\life\x.csv'}, True),
    ("Bash", {"command": 'cp data/x.csv "C:/work/Signal/life/ -t data"'}, True),
    ("Bash", {"command": 'cp data/x.csv "/home/sam/work/Signal/life/ -t data"'}, True),
    # cp's `-t` is trusted only in a plain statement; else its last argument (regressions).
    ("Bash", {"command": "cp -- -t /tmp/a C:/work/Signal/life/"}, True),
    ("Bash", {"command": "cp -bS -t /tmp/a C:/work/Signal/life/x"}, True),
    ("Bash", {"command": "cp /tmp/evil -t /tmp/a C:/work/Signal/life/"}, True),  # POSIXLY_CORRECT
    ("Bash", {"command": "cp -t /tmp a $(touch C:/work/Signal/life/x)"}, True),
    ("PowerShell", {"command": "cp -t /tmp a\rcp a C:/work/Signal/life/x"}, True),  # PowerShell breaks on `\r`
    ("Bash", {"command": "cp <<< -t /tmp/a C:/work/Signal/life/x"}, True),  # the redirect takes `-t`
    ("Bash", {"command": "cp < -t /tmp/a C:/work/Signal/life/"}, True),
    ("Bash", {"command": "cp >& -t /tmp/a C:/work/Signal/life/"}, True),  # `>&-`, then word `t`
    ("Bash", {"command": "cp '-S' -t /tmp/a /tmp/evil C:/work/Signal/life/x"}, True),  # quoted flags
    ("Bash", {"command": "cp '--' -t /tmp/a /tmp/evil C:/work/Signal/life/x"}, True),
    ("Bash", {"command": 'cp -b"S" -t /tmp/a /tmp/evil C:/work/Signal/life/x'}, True),
    ("Bash", {"command": "cp '-t' C:/work/Signal/life/ /tmp/x"}, True),
    ("Bash", {"command": 'cp -t "/tmp" C:/work/Signal/life/x'}, True),  # quoted: last argument too
    # uutils and BusyBox cp take several `-t` folders and use the last (regressions).
    ("Bash", {"command": "cp -t /tmp/a -t C:/work/Signal/life/ /tmp/evil C:/work/Signal/life/x"}, True),
    ("Bash", {"command": "cp -t /tmp/a --t C:/work/Signal/life/ /tmp/evil C:/work/Signal/life/x"}, True),
    # bash reads a lone `\r` as part of a word, not a break (regressions).
    ("Bash", {"command": "touch a\r C:/work/Signal/life/x"}, True),
    ("Bash", {"command": "cp a\r C:/work/Signal/life/x"}, True),
    # bash splits only on space, tab and newline: `\v-t` and NBSP`-t` are sources (regressions).
    ("Bash", {"command": "cp \v-t /tmp/a /tmp/evil C:/work/Signal/life/"}, True),
    ("Bash", {"command": "cp -v \xa0-t /tmp/a /tmp/evil C:/work/Signal/life/"}, True),
    ("Bash", {"command": "curl --o ~/work/Signal/life/x https://example.org/x"}, True),
    ("Bash", {"command": "curl --o=~/work/Signal/life/x https://example.org/x"}, True),
]  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "tool_input", "blocked"), for_this_os(WRITE_TABLE))
async def test_personal_write_hook(make_ctx, tool: str, tool_input: dict, blocked: bool) -> None:
    output = await personal_write_hook(hook_input(tool, **tool_input), "u", {}, ctx=make_ctx(True))
    assert is_deny(output) is blocked


# ReDoS guard: a long run of `dd` once rescanned the rest of the line from every one
# (quadratic, seconds at 32 KB); it must still be checked well inside a hook's time.
_MAX_CHECK_SECONDS = 0.1


@pytest.mark.asyncio
async def test_personal_write_hook_stays_fast(make_ctx) -> None:
    command = "dd " * 2700 + " ~/work/Signal/life/a.md"
    started = time.perf_counter()
    await personal_write_hook(hook_input("Bash", command=command), "u", {}, ctx=make_ctx(True))
    assert time.perf_counter() - started < _MAX_CHECK_SECONDS
