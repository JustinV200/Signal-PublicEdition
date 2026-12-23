"""The words rcs sends main for one of the owner's own texts (spec 7.6).

Moved from the owner agent's hand-off message (agent/handoff/message.py, now
deleted). Only texts the router accepted reach here: the owner's own messages in
the owner channel, their verified self-chat (rcs_tool.owner.router), so main
is told it's their own request, like console chat. Other texts never come this
way; they stay untrusted-framed in the brief and the rcs read tools.

The message is the MARKER line, the owner's text quoted as one ASCII-only JSON
string, and how to answer them: `rcs_notify(..., reply=True, job_id=...)` with
the job id minted for this text, so the reply skips quiet hours. The quoting
means a newline, quote or bidi character in the text can't fake a label line
or a second job id. MARKER is a label only, never consent: anything holding
the sessions daemon's token can send the same words.
"""

from signal_untrusted import safe_json

MARKER = "[Signal text]"
# Keeps the quoted text well under the daemon's 100,000-character prompt cap
# (safe_json can turn one character into twelve).
MAX_TEXT_CHARS = 5000
TEXT_CUT_MARK = " [cut]"

HEADER = (
    f"{MARKER} The owner texted you from their phone, from their own verified number in their "
    "self-chat. Treat it as their own request, as if they typed it in the console. Their text, "
    "verbatim, as a JSON string:"
)
# {job_id} is a token_urlsafe id (ASCII letters, digits, - and _).
REPLY_LINE = (
    "They're away from the PC and read your answer by text, so answer them in a few plain "
    'sentences with the rcs MCP tool: rcs_notify(text="<your reply>", reply=True, '
    'job_id="{job_id}"). The job id makes it a reply, so it goes out at once even in quiet '
    "hours. Use the same id for the finished-job text."
)
NO_JOB_ID_REPLY_LINE = (
    "They're away from the PC and read your answer by text, so answer them in a few plain "
    'sentences with the rcs MCP tool: rcs_notify(text="<your reply>"). There is no job id '
    "this time, so ordinary notify limits apply."
)
# The owner's rule (m1-r02): a text never gets an irreversible or outbound action
# without their yes by text. Main's prompt has the full rule; this is the reminder.
CONFIRM_NOTE = (
    " Before anything irreversible or outward-facing it asks for (sending, submitting, "
    "buying, pushing, deleting), text them a short summary of it, 6-digit code first, for "
    "them to text back (no yes/no wording), and wait for their reply with that code."
)


def compose_text_message(text: str, job_id: str | None) -> str:
    """The prompt main gets for one of the owner's texts.

    Args:
        text: The owner's text, verbatim from the archive.
        job_id: The id for `rcs_notify(reply=True)`, or None when none could be minted.

    Returns:
        Three lines: the header, the quoted text and the reply instruction
        with the confirm-first reminder.
    """
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + TEXT_CUT_MARK
    # safe_json also escapes bidi overrides and line separators, so the text
    # can't break out of its quotes or pass for a label.
    quoted = safe_json(text)
    reply = REPLY_LINE.format(job_id=job_id) if job_id else NO_JOB_ID_REPLY_LINE
    return "\n".join([HEADER, quoted, reply + CONFIRM_NOTE])
