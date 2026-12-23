"""A fake gmcli for tests: prints recorded responses and logs every command line it gets.

Tests point the engine command at `[python, this file]` with this file's own
hash. The scenario JSON named by FAKE_GMCLI_SCENARIO says, per subcommand
("chats list", "doctor", "auth", "sync"...), what to print, what to put on
stderr, how long to sleep and which exit code to use. `capture: [from, to]`
copies one file to another at call time, so a test can see what state existed
when the command ran. A subcommand the scenario doesn't name exits 1. The
real phone and protocol are never touched.
"""

import json
import os
import sys
import time
from pathlib import Path

# Global flags that take a value (gmcli cmd/root.go); every other flag stands alone.
_VALUE_FLAGS = {"--store", "--log-level"}
_GROUPS = {"chats", "messages", "contacts", "send"}


def _subcommand(args: list[str]) -> str:
    """The scenario key: the first word, or the first two for a command group."""
    words, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in _VALUE_FLAGS:
            skip = True
        elif not arg.startswith("-"):
            words.append(arg)
    if words and words[0] in _GROUPS:
        return " ".join(words[:2])
    return words[0] if words else ""


def main() -> int:
    """Log the call, then answer it from the scenario."""
    scenario = json.loads(Path(os.environ["FAKE_GMCLI_SCENARIO"]).read_text(encoding="utf-8"))
    args = sys.argv[1:]
    with open(scenario["log"], "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(args) + "\n")
    response = scenario["responses"].get(_subcommand(args))
    if response is None:
        print("gmcli: unknown command in fake scenario", file=sys.stderr)
        return 1
    if "capture" in response:
        source, target = (Path(item) for item in response["capture"])
        target.write_text(source.read_text(encoding="utf-8") if source.exists() else "")
    time.sleep(response.get("sleep", 0))
    stdout = response.get("stdout", "")
    if "stdout_file" in response:
        stdout = Path(response["stdout_file"]).read_text(encoding="utf-8")
    elif not isinstance(stdout, str):
        stdout = json.dumps(stdout)
    sys.stdout.buffer.write(stdout.encode("utf-8"))
    print(response.get("stderr", ""), file=sys.stderr)
    return response.get("exit", 0)


if __name__ == "__main__":
    sys.exit(main())
