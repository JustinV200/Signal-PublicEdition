"""Strip the frames the tools put round outside text, and clean what a page shows.

Mail wraps every sender, subject and snippet in `<untrusted_email_content>` for the model;
rcs frames its JSON in `<untrusted_sms_content>`. The page renders text only, so the frame
goes and every string is cleaned and cut here, once, before it leaves the provider.
"""

import json
from typing import Any

from signal_console.server.tool_pages.frame import clean_text

EMAIL_TAG = "untrusted_email_content"
_EMAIL_OPEN, _EMAIL_CLOSE = f"<{EMAIL_TAG}>", f"</{EMAIL_TAG}>"


def unwrap_email(text: str) -> str:
    """`text` without the mail tool's outer tag pair (as is when it isn't wrapped).

    The tool defangs any tag name inside the text, so an exact pair at both ends can only
    be the outer one.
    """
    if text.startswith(_EMAIL_OPEN) and text.endswith(_EMAIL_CLOSE):
        return text.removeprefix(_EMAIL_OPEN).removesuffix(_EMAIL_CLOSE)
    return text


def framed_json(stdout: str, tag: str) -> Any:
    """The JSON inside the last stdout line that is exactly `<tag>...</tag>`.

    Raises:
        ValueError: There is no such line, or what is inside it isn't JSON.
    """
    open_tag, close_tag = f"<{tag}>", f"</{tag}>"
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith(open_tag) and line.endswith(close_tag):
            return json.loads(line.removeprefix(open_tag).removesuffix(close_tag))
    raise ValueError(f"no {tag} frame")


def shown(text: object, limit: int) -> str:
    """A string for the page: `text` without control or bidirectional marks, cut to `limit`."""
    return clean_text(str(text), limit)
