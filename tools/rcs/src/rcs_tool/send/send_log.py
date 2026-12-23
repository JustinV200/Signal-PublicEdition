"""log_send: every text to someone else, sent or not, in .state/sends.jsonl and the brief.

DESIGN.md 6.3: both record the time, the masked recipient (a saved contact's
name, "an unknown number ending 1234", "a group chat"), a copy of the text
cleaned as in section 4 and cut to 600 characters, the result, and for a
refusal or failure its fixed code only. The brief
entry is kind `done`, untrusted (an agent wrote the text; signal_brief frames
it), one per send. A failure to log is logged to daemon.log's logger, not
raised: the send itself has already happened or been refused.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime

from signal_brief import BriefLogError, BriefPaths, NewEntry, append_entry
from signal_jsonstate import StateFileError, state_lock

from rcs_tool.config import StatePaths
from rcs_tool.views import clean_line

log = logging.getLogger(__name__)

SENT, REFUSED, FAILED = "sent", "refused", "failed"
MAX_TITLE_CHARS = 140
MAX_COPY_CHARS = 600
BRIEF_SOURCE = "rcs"
_TITLES = {
    SENT: "Texted {who}",
    REFUSED: "Didn't text {who} (refused)",
    FAILED: "Text to {who} failed",
}


@dataclass(frozen=True)
class SendAttempt:
    """One rcs_send / rcs_send_new call's outcome.

    Attributes:
        tool: "rcs_send" or "rcs_send_new".
        label: The masked recipient (uncleaned).
        text: What the agent asked to send (uncleaned, uncut).
        result: SENT, REFUSED or FAILED.
        reason: The fixed RefusalCode ("DENIED", "AMBIGUOUS"...), "" when sent. Never the
            message: an ambiguous refusal's lists contacts.
    """

    tool: str
    label: str
    text: str
    result: str
    reason: str = ""


def log_send(
    paths: StatePaths, brief_paths: BriefPaths, attempt: SendAttempt, now: datetime
) -> None:
    """Append the attempt to sends.jsonl and log its brief entry; failures are logged only."""
    who = clean_line(attempt.label, MAX_TITLE_CHARS)
    copy = clean_line(attempt.text, MAX_COPY_CHARS)
    record = {
        "at": now.isoformat(),
        "tool": attempt.tool,
        "to": who,
        "text": copy,
        "result": attempt.result,
        "reason": attempt.reason,
    }
    try:
        with state_lock(paths.lock), paths.sends.open("a", encoding="utf-8") as sends:
            sends.write(json.dumps(record, ensure_ascii=False) + "\n")
    except (OSError, StateFileError) as error:
        log.warning("couldn't write %s: %s", paths.sends.name, error)
    title = clean_line(_TITLES[attempt.result].format(who=who), MAX_TITLE_CHARS)
    entry = NewEntry(kind="done", title=title, detail=copy, untrusted=True, source=BRIEF_SOURCE)
    try:
        append_entry(brief_paths, entry, now)
    except (BriefLogError, ValueError) as error:
        log.warning("a send's brief entry couldn't be logged: %s", error)
