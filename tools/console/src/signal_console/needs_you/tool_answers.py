"""The hook that saves a Home answer to a jobhunt question straight into profile.md.

Home answers close the brief wait first (`answer_item`). A jobhunt question's wait has no live
agent to tell, so this runs `jobhunt questions answer` right away; jobhunt is the one writer of
profile.md and checks the answer again itself. It passes `--from-home`, so jobhunt saves the
answer only when the wait is its own (a wait another session logged under a jobhunt key, with a
different question, is refused). If this fails, the answer stays on the wait and
the next `jobhunt questions sync` pulls it in, so nothing is lost.
"""

import logging
import re

from signal_brief import Entry

from signal_console.server.tool_pages.desk import answer_question

log = logging.getLogger(__name__)

JOBHUNT_KEY = re.compile(r"^jobhunt:(q-[0-9a-f]{10})$")
JOBHUNT_SOURCE = "jobhunt"


async def apply_tool_answer(entry: Entry) -> bool:
    """For a jobhunt question wait, save its stored answer to profile.md through jobhunt.

    Returns:
        True when saved. Any failure (unavailable, refused, conflict, ToolReadError) is logged
        with log.warning and returns False, leaving the answer on the wait.
    """
    content = entry.content
    match = JOBHUNT_KEY.match(content.key or "")
    # Only jobhunt's own waits: another source can't use this to reach profile.md.
    if not match or content.source != JOBHUNT_SOURCE or not content.answer:
        return False
    try:
        await answer_question(match.group(1), content.answer, False, from_home=True)
    except Exception as error:  # noqa: BLE001 - every failure falls back to "kept on the wait"
        log.warning("couldn't save the answer to %s for jobhunt: %s", entry.ref, error)
        return False
    return True
