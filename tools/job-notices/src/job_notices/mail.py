"""Searches, reads and sends through the mail tool's CLI (tools/mail).

Sending is only ever `mail send-self`, which can reach nobody but the owner.
"""

import json
import os
import subprocess
from pathlib import Path

from job_notices.paths import REPO_ROOT
from job_notices.reports import Email

TIMEOUT_S = 120
PAGE_SIZE = 50
MAX_PAGES = 6
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class MailProblem(RuntimeError):
    """The mail tool failed; the message is its own last error line."""


def search_mail(account: str, query: str) -> list[dict]:
    """Every message matching `query`.

    Raises:
        MailProblem: A search failed, or there are more than MAX_PAGES pages.
    """
    found: list[dict] = []
    token = ""
    for _ in range(MAX_PAGES):
        page_args = [f"--page-token={token}"] if token else []
        page = _json(["search", account, query, "--max", str(PAGE_SIZE), "--paged", *page_args])
        found += page.get("messages") or []
        token = page.get("next_page_token") or ""
        if not token:
            return found
    raise MailProblem(f"more than {MAX_PAGES * PAGE_SIZE} new emails; check the inbox by hand")


def read_mail(account: str, message_id: str) -> dict:
    """One message with its body. Raises MailProblem."""
    return _json(["read", account, message_id])


def send_to_owner(email: Email, body_file: Path) -> None:
    """Email the owner. The body stays in body_file afterwards. Raises MailProblem."""
    body_file.parent.mkdir(parents=True, exist_ok=True)
    body_file.write_text(email.body, encoding="utf-8", newline="\n")
    _mail(["send-self", f"--subject={email.subject}", "--body-file", str(body_file)])


def _json(args: list[str]) -> dict:
    try:
        return json.loads(_mail(args))
    except ValueError as error:
        raise MailProblem("the mail tool's reply wasn't JSON") from error


def _mail(args: list[str]) -> str:
    project = str(REPO_ROOT / "tools" / "mail")
    argv = ["uv", "run", "--project", project, "--frozen", "--no-sync", "mail", *args]
    # The mail CLI would otherwise write in the locale's code page. This tool's own venv
    # variable is dropped so uv doesn't warn about it.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        done = subprocess.run(
            argv, cwd=REPO_ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", errors="replace", timeout=TIMEOUT_S, creationflags=NO_WINDOW,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as error:
        raise MailProblem(f"the mail tool didn't run: {type(error).__name__}") from error
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines() or ["no error text"]
        raise MailProblem(lines[-1][-300:])
    return done.stdout
