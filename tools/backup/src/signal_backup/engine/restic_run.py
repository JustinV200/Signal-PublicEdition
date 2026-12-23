"""One restic call against one repo, and its errors in words."""

import json
from collections.abc import Iterator
from pathlib import Path

from signal_backup import proc
from signal_backup.errors import BackupError, NotFinished, WrongKey

# restic's exit codes.
EXIT_UNREADABLE = 3
EXIT_LOCKED = 11
EXIT_WRONG_KEY = 12
_WORDS_LIMIT = 300


def json_lines(text: str) -> Iterator[dict]:
    """The JSON objects among restic's lines, one at a time (a listing is long); plain-text
    lines are skipped.
    """
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                yield json.loads(line)
            except ValueError:
                continue  # a path on a plain line may start with "{"


def failure_words(done: proc.Done) -> str:
    """restic's own last words about why it stopped."""
    messages = [m["message"] for m in json_lines(done.err) if isinstance(m.get("message"), str)]
    lines = messages or done.err.strip().splitlines() or [f"exit code {done.code}"]
    return lines[-1][:_WORDS_LIMIT]


class ResticRunner:
    """A restic binary bound to a repo and its key file."""

    def __init__(self, binary: Path, repo: Path, key_file: Path) -> None:
        self.binary = binary
        self.repo = repo
        self.key_file = key_file

    def run(self, args: list[str], timeout_s: float, ok: tuple[int, ...] = (0,)) -> proc.Done:
        """Run `restic <args>`.

        Raises:
            WrongKey: The key doesn't open the repo.
            NotFinished: The repo is locked, or restic hit the time limit.
            BackupError: It exited with a code not in `ok`, or couldn't run.
        """
        env = {
            "GOMAXPROCS": "2",
            "RESTIC_PASSWORD_FILE": str(self.key_file),
            "RESTIC_REPOSITORY": str(self.repo),
        }
        command = [str(self.binary), "--no-cache", "--json", *args]
        done = proc.run_program(command, env=env, timeout_s=timeout_s)
        if done.code == EXIT_WRONG_KEY:
            raise WrongKey("the key doesn't open the backup")
        if done.code == EXIT_LOCKED:
            raise NotFinished(f"restic {args[0]}: the backup is locked: {failure_words(done)}")
        if done.code not in ok:
            raise BackupError(f"restic {args[0]} failed: {failure_words(done)}")
        return done
