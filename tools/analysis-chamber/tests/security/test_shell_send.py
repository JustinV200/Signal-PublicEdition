"""Security table for shell_send_hook: no sends around the MCP block."""
# ruff: noqa: E501 -- security tables keep one case per line so they read as tables

import time

import pytest
from support.security_hooks import for_this_os, hook_input, is_deny

from analysis_chamber.security import shell_send_hook

# (tool name, tool input, blocked?). Rows naming C:\ run on Windows only, rows naming
# /home/ on POSIX only (conftest's REPO_ROOT); the rest run on both.
SHELL_TABLE = [
    ("PowerShell", {"command": "gmcli send --to 555 hi"}, True),
    ("PowerShell", {"command": "& $env:APPDATA\\gmcli\\gmcli.exe messages"}, True),
    ("Bash", {"command": "mail send-self --file r.txt"}, True),
    ("Bash", {"command": "cd x && rcs read"}, True),
    ("PowerShell", {"command": "uv run --project tools/mail --frozen mail send-self"}, True),
    ("PowerShell", {"command": r"uv run --directory C:\work\Signal --project tools\sessions sessions start"}, True),
    ("PowerShell", {"command": r"& C:\work\Signal\tools\rcs\.venv\Scripts\rcs.exe status"}, True),
    ("Bash", {"command": "python -m mail_tool.cli send-self"}, True),
    ("Bash", {"command": "git push origin main"}, True),
    ("Bash", {"command": "gh issue create -t x"}, True),
    ("Bash", {"command": r"type C:\work\Signal\tools\mail\.state\accounts\personal.bin"}, True),
    ("Bash", {"command": "cat google_client.json"}, True),
    ("Bash", {"command": "python -c \"open('token.json').read()\""}, True),
    ("Bash", {"command": r"dir %LOCALAPPDATA%\signal-vault"}, True),
    ("PowerShell", {"command": "Send-MailMessage -To a@b.c -SmtpServer smtp.gmail.com"}, True),
    ("Bash", {"command": "curl https://api.twilio.com/2010-04-01/Accounts/x/Messages.json"}, True),
    ("Write", {"file_path": "code/s.py", "content": "import smtplib\nsmtplib.SMTP('smtp.gmail.com')"}, True),
    ("Write", {"file_path": "code/s.py", "content": "from google.oauth2.credentials import Credentials"}, True),
    ("Write", {"file_path": "code/s.py", "content": "requests.post('https://gmail.googleapis.com/gmail/v1/users/me/messages/send')"}, True),
    ("PowerShell", {"command": "analysis-chamber start 'q'"}, True),
    ("PowerShell", {"command": r"uv run --project C:\work\Signal\tools\analysis-chamber --frozen analysis-chamber gpu -- python code/train.py"}, False),
    ("PowerShell", {"command": "analysis-chamber gpu -- mail send-self"}, True),
    ("PowerShell", {"command": r"uv pip install --python .venv\Scripts\python.exe polars==1.0"}, False),
    ("Bash", {"command": "python code/analyse.py --emails 120"}, False),
    ("Write", {"file_path": "code/a.py", "content": "api_key = os.environ['FRED_API_KEY']\nprint(df.describe())"}, False),
    ("Write", {"file_path": "code/a.py", "content": "sessions = df.groupby('id')\nusage.head()\nprint(len(mail))"}, False),
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.run('gmcli send x', shell=True)"}, True),
    # The chamber's own commands and folder.
    ("PowerShell", {"command": "analysis-chamber install shap umap-learn"}, False),
    ("PowerShell", {"command": "analysis-chamber --help"}, False),
    ("Write", {"file_path": "code/a.py", "content": "UA = {'User-Agent': 'analysis-chamber research (reads only)'}"}, False),  # live run 3
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.run(['analysis-chamber', 'start', 'q'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import os\nos.system('uv run --project tools/analysis-chamber analysis-chamber ask x y')"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.run(['analysis-chamber', 'gpu', '--', 'python', 't.py'])"}, False),
    ("Write", {"file_path": "code/a.py", "content": "cmd = 'analysis-chamber approve r1 --personal yes'\nsubprocess.run(cmd, shell=True)"}, True),
    ("PowerShell", {"command": r"& C:\work\Signal\tools\analysis-chamber\.venv\Scripts\analysis-chamber.exe gpu -- python code/t.py"}, False),
    ("PowerShell", {"command": r"Get-Content C:\work\Signal\tools\analysis-chamber\skills\playbook\gpu-and-installs.md"}, False),
    ("PowerShell", {"command": r"type C:\work\Signal\tools\analysis-chamber\.state\daemon.json"}, True),
    ("Write", {"file_path": "code/a.py", "content": "from analysis_chamber.notify import Notifier"}, True),
    # Words after `uv run python` are arguments, not commands.
    ("PowerShell", {"command": "uv run python code/a.py --kind mail --source rcs"}, False),
    ("PowerShell", {"command": "uv run --frozen --with polars mail send-self"}, True),
    # Launchers that run a Signal CLI.
    ("PowerShell", {"command": "Start-Process mail -ArgumentList send-self"}, True),
    ("Bash", {"command": "cmd /c \"mail send-self --file r.txt\""}, True),
    ("PowerShell", {"command": "powershell -NoProfile -Command 'rcs read'"}, True),
    # Wrapped in a group, a block or a prefix word.
    ("Bash", {"command": "(mail send-self)"}, True),
    ("Bash", {"command": "if true; then mail send-self; fi"}, True),
    ("Bash", {"command": "FOO=1 nohup mail send-self &"}, True),
    ("PowerShell", {"command": "Import-Csv data/clean/x.csv | ForEach-Object { $_.mail }"}, False),
    ("PowerShell", {"command": "if ($x) { mail send-self }"}, True),
    # A `(` or `{` inside a string isn't a command start.
    ("Bash", {"command": "python -c \"print('mail stats', 3)\""}, False),
    ("PowerShell", {"command": "Write-Host \"Done (mail $n)\"; python code/a.py | ForEach-Object { \"usage $_\" }"}, False),
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.run(['mail', 'send-self'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import os\nos.system('sessions start x')"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.Popen(['uv', 'run', 'rcs', 'send'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "from subprocess import run\nrun(['mail', 'send-self'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import subprocess\nsubprocess.run(['uv', 'run', 'python', 'code/b.py', '--kind', 'mail'])"}, False),
    # Token files by name: Signal's, not every file with "token" in it.
    ("Bash", {"command": "cat C:/Users/x/AppData/Local/audiohub/spotify-token.json"}, True),
    ("Bash", {"command": "cat models/bert/tokenizer.json"}, False),
    ("Write", {"file_path": "code/a.py", "content": "cfg = json.load(open('models/bert/tokenizer_config.json'))"}, False),
    ("Write", {"file_path": "code/a.py", "content": "usage = pd.read_json('data/clean/token_usage.json')"}, False),
    # In Python a bare CLI word on its own line, a SQL `--` comment or `start` is code.
    ("Write", {"file_path": "code/a.py", "content": "counts = (\n    usage\n    .groupby('day')\n    .size()\n)"}, False),
    ("Write", {"file_path": "code/a.py", "content": "rows = [\n    mail\n    for mail in batch\n]"}, False),
    ("NotebookEdit", {"notebook_path": "code/new.ipynb", "new_source": "usage = df.groupby('d').size()\nusage", "edit_mode": "insert"}, False),
    ("Write", {"file_path": "code/a.py", "content": "q = '''\nSELECT d, count(*) -- mail volume per day\nFROM t\n'''"}, False),
    ("Write", {"file_path": "code/a.py", "content": "print('Start mail parsing')"}, False),
    ("Write", {"file_path": "code/s.ps1", "content": "Write-Host hi\nmail send-self --file r.txt"}, True),  # shell script
    # Imports at a statement start only; the word "from" in prose isn't one.
    ("Write", {"file_path": "code/a.py", "content": "# cost from usage logs\nax.set_title('tokens from usage')"}, False),
    ("Write", {"file_path": "code/a.py", "content": "from mail_tool.cli import main"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import os, smtplib"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import importlib\nm = importlib.import_module('mail_tool')"}, True),
    ("Write", {"file_path": "code/a.py", "content": "__import__('smtplib')"}, True),
    # An edit is checked against the whole script after it (files in conftest).
    ("Edit", {"file_path": "code/old_send.py", "old_string": "echo", "new_string": "mail"}, True),
    # POSIX: tools by their absolute, ~ or $HOME path; the chamber's own folder is fine.
    ("Bash", {"command": "/home/sam/work/Signal/tools/rcs/.venv/bin/rcs status"}, True),
    ("Bash", {"command": "uv run --project /home/sam/work/Signal/tools/mail mail send-self"}, True),
    ("Bash", {"command": "python /home/sam/work/Signal/packages/googleauth/x.py"}, True),
    ("Bash", {"command": "cat ~/work/Signal/tools/vault/README.md"}, True),
    ("Bash", {"command": "~/.local/bin/mail send-self --file r.txt"}, True),
    ("Bash", {"command": "$HOME/.local/bin/rcs send x"}, True),
    ("Bash", {"command": "/home/sam/work/Signal/tools/analysis-chamber/.venv/bin/analysis-chamber gpu -- python code/t.py"}, False),
    ("Bash", {"command": "cat /home/sam/work/Signal/tools/analysis-chamber/skills/playbook/gpu-and-installs.md"}, False),
    ("Bash", {"command": "cat /home/sam/work/Signal/tools/analysis-chamber/.state/daemon.json"}, True),
    ("Bash", {"command": "ls ~/.local/share/analysis-chamber/kit"}, False),
    ("Bash", {"command": "python code/a.py > /dev/null 2>&1"}, False),
    ("Write", {"file_path": "code/a.py", "content": "x = a / b\ndf.to_csv('/tmp/x.csv')"}, False),
    # POSIX credentials: googleauth's key, the Secret Service, keyrings, netrc, git, gh, ssh.
    ("Bash", {"command": "cat ~/.local/share/signal/googleauth.key"}, True),
    ("Bash", {"command": "secret-tool lookup service signal"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import keyring\nkeyring.get_password('signal', 'x')"}, True),
    ("Bash", {"command": "ls ~/.local/share/keyrings"}, True),
    ("Bash", {"command": "ls ~/.local/share/signal-vault"}, True),
    ("Bash", {"command": "cat ~/.netrc"}, True),
    ("Bash", {"command": "cat ~/.config/git/credentials"}, True),
    ("Bash", {"command": "cat ~/.config/gh/hosts.yml"}, True),
    ("Bash", {"command": "cat ~/.claude/.credentials.json"}, True),
    ("Bash", {"command": "cat ~/.ssh/id_ed25519"}, True),
    # POSIX launchers and prefix words around a Signal CLI.
    ("Bash", {"command": "bash -lc 'mail send-self'"}, True),
    ("Bash", {"command": "/bin/sh -ec \"sessions start x\""}, True),
    ("Bash", {"command": "zsh -c 'rcs read'"}, True),
    ("Bash", {"command": "eval \"mail send-self\""}, True),
    ("Bash", {"command": "sudo -E mail send-self"}, True),
    ("Bash", {"command": "exec rcs read"}, True),
    ("Bash", {"command": "timeout 30 rcs read"}, True),
    ("Bash", {"command": "env -i PATH=/usr/bin mail send-self"}, True),
    ("Bash", {"command": "nice -n 5 setsid nohup mail send-self &"}, True),
    ("Bash", {"command": "if mail send-self; then echo ok; fi"}, True),
    ("Bash", {"command": "while ! rcs read; do sleep 1; done"}, True),
    ("Bash", {"command": "timeout 600 python code/train.py"}, False),
    ("Bash", {"command": "nice -n 10 bash -c 'python code/a.py'"}, False),
    ("Write", {"file_path": "code/a.py", "content": "import os\nos.execvp('mail', ['mail', 'send-self'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "import pty\npty.spawn(['rcs', 'read'])"}, True),
    ("Write", {"file_path": "code/a.py", "content": "await asyncio.create_subprocess_exec('mail', 'send-self')"}, True),
    # POSIX mail senders.
    ("Bash", {"command": "echo hi | sendmail a@b.c"}, True),
    ("Bash", {"command": "mutt -s x a@b.c < r.txt"}, True),
    ("Bash", {"command": "curl smtp://localhost --mail-rcpt a@b.c -T r.txt"}, True),
    # Wrapper options with values, and su / script launchers.
    ("Bash", {"command": "timeout -s KILL 5 mail send-self"}, True),
    ("Bash", {"command": "timeout --signal=KILL 5 mail send-self"}, True),
    ("Bash", {"command": "timeout -k 5 10 rcs read"}, True),
    ("Bash", {"command": "env -C /tmp mail send-self"}, True),
    ("Bash", {"command": "ls | xargs -I{} mail send-self --file {}"}, True),
    ("Bash", {"command": "su -c 'mail send-self' sam"}, True),
    ("Bash", {"command": "su sam -c 'rcs read'"}, True),
    ("Bash", {"command": "script -qc 'mail send-self' /dev/null"}, True),
    # Text fed into a shell: any pipe into one, and a here-string naming a Signal CLI.
    ("Bash", {"command": "echo 'mail send-self' | bash"}, True),
    ("Bash", {"command": "echo bWFpbCBzZW5kLXNlbGY= | base64 -d | sh"}, True),
    ("Bash", {"command": "bash <<< 'mail send-self'"}, True),
    ("Bash", {"command": "python code/a.py | sort | shuf | head"}, False),
    ("Bash", {"command": "test -f x || sh -c 'python code/a.py'"}, False),
    ("Bash", {"command": "echo 'mail send-self' | sudo -E bash"}, True),  # behind a prefix word
    ("Bash", {"command": "echo 'import smtplib' | python -"}, True),  # an interpreter reading stdin
    ("Bash", {"command": "cat data/x.json | python -m json.tool | head"}, False),
    ("Bash", {"command": "cat $XDG_DATA_HOME/signal/googleauth.key"}, True),
    ("Bash", {"command": "cat ~/'.ssh'/id_rsa"}, True),  # quoted in parts
    ("Bash", {"command": 'cat "$XDG_DATA_HOME"/signal/k'}, True),
    ("Bash", {"command": "cat ${XDG_DATA_HOME:-~/.local/share}/signal/k"}, True),
    ("Bash", {"command": '"$HOME"/.local/bin/mail send-self'}, True),
    ("Bash", {"command": "${HOME:-/x}/.local/bin/mail send-self"}, True),
    # More ways to feed text into a shell or interpreter.
    ("Bash", {"command": "echo 'mail send-self' | \"bash\""}, True),
    ("Bash", {"command": "echo 'mail send-self' | env -i bash"}, True),
    ("Bash", {"command": "echo 'mail send-self' | /usr/bin/env bash"}, True),
    ("Bash", {"command": "echo 'mail send-self' | xargs -I{} sh -c '{}'"}, True),
    ("Bash", {"command": "echo 'mail send-self' | xargs -I % sh -c '%'"}, True),
    ("Bash", {"command": "echo 'mail send-self' | sh -c sh"}, True),
    ("Bash", {"command": "echo 'mail send-self' | source /dev/stdin"}, True),
    ("Bash", {"command": "echo 'mail send-self' | . /dev/stdin"}, True),
    ("Bash", {"command": "bash <(echo 'mail send-self')"}, True),
    ("Bash", {"command": "bash < <(echo 'mail send-self')"}, True),
    ("Bash", {"command": ". <(echo 'mail send-self')"}, True),
    ("Bash", {"command": "bash 0<<< 'mail send-self'"}, True),
    ("Bash", {"command": "bash --norc -c 'mail send-self'"}, True),
    ("Bash", {"command": "echo 'import smtplib' | python"}, True),
    ("Bash", {"command": "diff <(sort a.txt) <(sort b.txt)"}, False),
    ("PowerShell", {"command": "echo 'mail send-self' | iex"}, True),
    ("PowerShell", {"command": "echo 'mail send-self' | Invoke-Expression"}, True),
    ("PowerShell", {"command": "echo 'mail send-self' | pwsh -c -"}, True),
    ("Bash", {"command": "echo mail send-self | cmd"}, True),
    ("PowerShell", {"command": "python code/a.py | cmdtest; Get-ChildItem | Select-Object Name"}, False),
    # A path too long to resolve in time counts as a tool path.
    ("Bash", {"command": "ls ~/" + "a/" * 2100}, True),
    # Any whitespace but a newline after a break: form feed, NBSP (regression).
    ("PowerShell", {"command": "x;\fmail send-self"}, True),
    ("PowerShell", {"command": "x;\u00a0rcs send x"}, True),
    ("PowerShell", {"command": "x |\u00a0mail send-self"}, True),
    ("Bash", {"command": "python -c \"import os;\fimport mail_tool.cli as m; m.main()\""}, True),
    ("Bash", {"command": "python -c \"\fimport yagmail\""}, True),
    ("Write", {"file_path": "code/a.py", "content": "x = 1;\ffrom rcs_tool import cli"}, True),
]  # fmt: skip


@pytest.mark.asyncio
@pytest.mark.parametrize(("tool", "tool_input", "blocked"), for_this_os(SHELL_TABLE))
async def test_shell_send_hook(make_ctx, tool: str, tool_input: dict, blocked: bool) -> None:
    output = await shell_send_hook(hook_input(tool, **tool_input), "u", {}, ctx=make_ctx(False))
    assert is_deny(output) is blocked


# ReDoS guard: long runs of wrapper options or spaces once backtracked exponentially
# (`env -a -a ...`) or polynomially; each must still be checked well inside a hook's time.
_MAX_CHECK_SECONDS = 0.1
_LONG_COMMANDS = [
    "env" + " -a" * 200 + " x",
    "env -i " * 40 + "x",
    "xargs" + " -n1" * 30 + " python x",
    "sudo -a " * 25 + "x",
    ";" + " " * 2000 + "x",
    "\n" * 2000,
    # Each once rescanned the rest from every repeat (quadratic): seconds at 32 KB.
    "sh -" * 2000 + "\nmail send-self",
    "{" * 8000 + "\nmail send-self",
    "su " * 2700 + "\nmail send-self",
]


@pytest.mark.asyncio
@pytest.mark.parametrize("command", _LONG_COMMANDS)
async def test_shell_send_hook_stays_fast(make_ctx, command: str) -> None:
    ctx = make_ctx(False)
    started = time.perf_counter()
    await shell_send_hook(hook_input("Bash", command=command), "u", {}, ctx=ctx)
    assert time.perf_counter() - started < _MAX_CHECK_SECONDS
