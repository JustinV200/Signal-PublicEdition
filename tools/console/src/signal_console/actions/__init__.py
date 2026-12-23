"""Public API of signal_console.actions: check a console button and run it directly.

The console server runs every button itself (no orchestrator turn): the voice
hub through signal_console.hub, the whiteboard and sleepmode through their CLIs, and quote_name
(a save name as the console shows it) and is_invisible (the hidden-character
ranges it escapes).
"""

from signal_console.actions.cli_process import StepFailed
from signal_console.actions.errors import ActionError
from signal_console.actions.plans import (
    BOARD_LOCK,
    SAVE_ACTIONS,
    SLEEP_LOCK,
    ActionPlan,
    HubStep,
    WhiteboardStep,
    plan_action,
)
from signal_console.actions.quoting import is_invisible, quote_name
from signal_console.actions.sleep_plans import SleepStep
from signal_console.actions.sleepmode_cli import run_sleepmode
from signal_console.actions.steps import ActionTools, run_step
from signal_console.actions.whiteboard_cli import run_whiteboard

__all__ = [
    "BOARD_LOCK",
    "SAVE_ACTIONS",
    "SLEEP_LOCK",
    "ActionError",
    "ActionPlan",
    "ActionTools",
    "HubStep",
    "SleepStep",
    "StepFailed",
    "WhiteboardStep",
    "is_invisible",
    "plan_action",
    "quote_name",
    "run_sleepmode",
    "run_step",
    "run_whiteboard",
]
