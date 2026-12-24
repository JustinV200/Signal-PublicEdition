# read_only

The owner's list of commands that run without asking, because they only read. Common ones need no entry: Claude Code has its own set, Codex runs commands in a sandbox, and for local agents `agents/local/readers.py` knows some.

- `ListedCommands(path)`: the owner's list, `.state/read-only-commands.json`, changed with `sessions read-only add|remove "COMMAND"`. `ApprovalGate` checks it for every agent (Claude, Codex, local) on every call; a room's agent never gets it.
  - An entry is a whole command: the program's full path with forward slashes (`/usr/bin/x`, `C:/tools/x.exe`), then plain words. `*` on its own stands for one word the agent picks, never an option or a path with a slash (a bare file name fits).
  - The call has to match word by word, single spaces included. No allowed character means anything to Bash or PowerShell, so pipes, redirects, second commands and substitutions never match. The full path keeps out a program of the same name earlier in PATH.
  - Shells, interpreters and other common programs that can run another, or change or send files, are refused, and so is a program inside the agent's own folder.
  - In a private job, entries with a `*` still ask: the word could carry the job's text to whatever the program contacts.
  - An unreadable file or an odd entry allows nothing.
- `listed_text(commands)`: the lines about the list in an agent's prompt, since it has to type the command exactly. A running agent learns of a new entry when it next starts.

Known limits:

- An entry is only as read-only as its program, which Signal can't check. Don't list one that changes or sends anything, or that loads code from a folder agents work in.
- What stops an agent changing the list is what guards every switch in `.state`: its file tools are denied there and its shell asks. Under full auto its shell doesn't ask.
- Under full auto, a listed command gets no brief entry, unlike other calls.

Depends on: nothing in Signal.
