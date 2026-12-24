"""mail_digest.rollover: starts each new week in life/ by code, with no model involved.

The digest and the assignment checker call roll_over before they read the week
(through steps.roll_week), and `mail-digest rollover` runs it by hand
(digest/rollover_cli.py).
"""

from mail_digest.rollover.carry import carried_since
from mail_digest.rollover.plan_text import template_todos
from mail_digest.rollover.roll import BETWEEN_TERMS, RolloverResult, describe, roll_over
from mail_digest.rollover.templates import TemplateError, fill_template
from mail_digest.rollover.weeks import week_of

__all__ = [
    "BETWEEN_TERMS",
    "RolloverResult",
    "TemplateError",
    "carried_since",
    "describe",
    "fill_template",
    "roll_over",
    "template_todos",
    "week_of",
]
