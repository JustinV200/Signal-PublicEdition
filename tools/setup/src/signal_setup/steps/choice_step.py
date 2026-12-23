"""The choice step kind: pick one of a step's options and store it as an answer.

The pick goes in progress `answers` under the step's `key`, the way an email step
stores {email}, so a later run step can name it in its argv as {key} (run.py fills it).
No answer (Enter at the terminal, or nobody there to ask) takes the step's default.
"""

from typing import TYPE_CHECKING, Any

from signal_setup import progress
from signal_setup.registry import Step
from signal_setup.steps.settings_step import NEEDS_INPUT

if TYPE_CHECKING:  # run.py imports this module, so a real import would be circular
    from signal_setup.steps.run import Asker


def _match(step: Step, typed: str) -> str | None:
    """The option value `typed` names: its value, its label, or its 1-based number."""
    typed = typed.strip()
    for number, option in enumerate(step.options, start=1):
        if typed.lower() in (option["value"].lower(), option.get("label", "").lower(), str(number)):
            return option["value"]
    return None


def _ask(step: Step, asker: "Asker") -> str | None:
    """The picked value, the default when there's no answer, or None for a bad one.

    At the terminal the options are listed and a bad answer asks again; with nobody
    there (the agent, the setup window) it's refused (None).
    """
    for number, option in enumerate(step.options if asker.interactive else (), start=1):
        mark = " (default)" if option["value"] == step.default_option else ""
        asker.say(f"  {number}. {option.get('label', option['value'])}{mark}")
    while True:
        typed = asker.text(f"{step.title}: a number or name")
        if not typed:
            return step.default_option
        value = _match(step, typed)
        if value is not None or not asker.interactive:
            return value
        asker.say(f"'{typed}' isn't one of the options.")


def run_choice(step: Step, data: dict[str, Any], asker: "Asker") -> str:
    """Ask for the step's pick and store it as the answer `step.key`.

    Args:
        step: The choice step (its options, default and key checked by the registry).
        data: The progress; its `answers` gets the pick.
        asker: The terminal, the agent's flags (--value) or nobody (steps.run.Asker).

    Returns:
        'done', or NEEDS_INPUT for a value that isn't one of the options.
    """
    value = _ask(step, asker)
    if value is None:
        asker.say("Not one of: " + ", ".join(o["value"] for o in step.options))
        return NEEDS_INPUT
    data["answers"][step.key] = value
    return progress.DONE
