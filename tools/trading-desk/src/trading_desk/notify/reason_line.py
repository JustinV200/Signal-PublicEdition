"""reason_line: the one plain line that leads a trade's text and its console row (D81).

The parts are model text (untrusted), so each goes through clean_text before it's joined.
"""

from trading_desk.notify.clean import clean_text

LINE_CHARS = 140
# Each part is cleaned before composing, so a part that was only a link reads as missing.
PART_CHARS = 400
NONE_STATED = "none stated"
NOT_STATED = "not stated"
SEPARATOR = " · "


def reason_line(catalyst: str, why: str, rationale: str) -> str:
    """The one plain line for a trade (D81), cleaned with clean_text (no links, no control
    characters, one line) and cut to LINE_CHARS with "...".

    - catalyst or why given: "Catalyst: <catalyst or 'none stated'> · Why: <why, else the
      rationale, else 'not stated'>"
    - neither (older or close-only trades): "Why: <rationale>"
    - nothing at all: "".
    """
    catalyst, why, rationale = (clean_text(part, PART_CHARS) for part in (catalyst, why, rationale))
    if catalyst or why:
        line = (
            f"Catalyst: {catalyst or NONE_STATED}{SEPARATOR}Why: {why or rationale or NOT_STATED}"
        )
    else:
        line = f"Why: {rationale}" if rationale else ""
    return clean_text(line, LINE_CHARS)
