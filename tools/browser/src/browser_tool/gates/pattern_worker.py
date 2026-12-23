"""The child process that matches the owner's own patterns (run as `python -I <this file>`).

Why a separate process: a pattern that backtracks for ages can't freeze the browser
server, which kills this child instead (gates/custom_patterns.py). Stdlib only; it
imports nothing from browser_tool so `-I` can run it by path.

Protocol, one JSON object per line. In: first line {"patterns": [...]}, then one
{"texts": [...]} per check. Out: {"ready": true}, then one {"index": n | null} per
check, n being the first pattern (in list order) that matches any text.
"""

import json
import re
import sys


def main() -> None:
    """Compile the patterns, say ready, then answer checks until stdin closes."""
    patterns = [re.compile(p, re.IGNORECASE) for p in json.loads(sys.stdin.readline())["patterns"]]
    print(json.dumps({"ready": True}), flush=True)
    for line in sys.stdin:
        texts = json.loads(line)["texts"]
        found = next(
            (n for n, p in enumerate(patterns) if any(p.search(text) for text in texts)), None
        )
        print(json.dumps({"index": found}), flush=True)


if __name__ == "__main__":
    main()
