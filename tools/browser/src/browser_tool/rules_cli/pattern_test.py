"""`browser-rules test-pattern`: does an ask pattern match some text?

The match runs in a separate `python -I` child with a hard timeout, never in this
process (the console's or the browser server's), so a pattern that slipped past the
static check still can't freeze either of them. Unsafe or invalid patterns are refused
before any child starts.
"""

import json
import subprocess
import sys
from collections.abc import Callable
from typing import Any

from browser_tool.config import pattern_problem

MAX_TEXT_CHARS = 500
TIMEOUT_S = 2.0
# The child reads {"pattern", "text"} from stdin and prints true or false (as the gates match).
MATCH_SNIPPET = (
    "import json, re, sys\n"
    "data = json.load(sys.stdin)\n"
    "print('true' if re.search(data['pattern'], data['text'], re.IGNORECASE) else 'false')\n"
)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def try_pattern(
    pattern: str,
    text: str,
    run: Callable[..., Any] = subprocess.run,
    timeout_s: float = TIMEOUT_S,
) -> dict[str, Any]:
    """Test `pattern` against `text` in a child process.

    Args:
        pattern: The ask pattern (a case-insensitive regex).
        text: What to try it on, at most 500 characters.
        run: subprocess.run, replaceable in tests.
        timeout_s: Seconds before the child is killed.

    Returns:
        {"ok": True, "matches": bool}, or {"ok": False, "words": ...} for an unsafe or
        invalid pattern, a text that's too long, a timeout, or a child that failed.
    """
    problem = pattern_problem(pattern)
    if problem:
        return {"ok": False, "words": f"This pattern {problem}."}
    if len(text) > MAX_TEXT_CHARS:
        return {"ok": False, "words": f"Try at most {MAX_TEXT_CHARS} characters."}
    try:
        done = run(
            [sys.executable, "-I", "-c", MATCH_SNIPPET],
            input=json.dumps({"pattern": pattern, "text": text}),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            creationflags=_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "words": "took too long: this pattern could freeze the browser; simplify it",
        }
    except OSError:
        return {"ok": False, "words": "couldn't test the pattern"}
    answer = done.stdout.strip()
    if done.returncode != 0 or answer not in ("true", "false"):
        return {"ok": False, "words": "couldn't test the pattern"}
    return {"ok": True, "matches": answer == "true"}
